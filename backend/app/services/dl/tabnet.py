from typing import Tuple
import torch
import torch.nn as nn
import torch.nn.functional as F


class Sparsemax(nn.Module):
    """Sparsemax activation (Martins & Astudillo, 2016) used in TabNet attention masks."""

    def forward(self, input_tensor: torch.Tensor) -> torch.Tensor:
        dim = -1
        sorted_input, _ = torch.sort(input_tensor, descending=True, dim=dim)
        cumsum = torch.cumsum(sorted_input, dim=dim)
        k = torch.arange(1, input_tensor.size(dim) + 1, device=input_tensor.device, dtype=input_tensor.dtype)
        support = 1 + k * sorted_input > cumsum
        k_z = support.sum(dim=dim, keepdim=True).clamp(min=1)
        tau = (torch.gather(cumsum, dim, k_z - 1) - 1) / k_z.to(input_tensor.dtype)
        return torch.clamp(input_tensor - tau, min=0.0)


class GhostBatchNorm(nn.Module):
    """Ghost Batch Normalization as specified in Arik & Pfister (TabNet, AAAI 2021)."""

    def __init__(self, num_features: int, virtual_batch_size: int = 64, momentum: float = 0.02) -> None:
        super().__init__()
        self.num_features = num_features
        self.virtual_batch_size = virtual_batch_size
        self.bn = nn.BatchNorm1d(num_features, momentum=momentum)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if not self.training or x.size(0) <= self.virtual_batch_size:
            return self.bn(x)
        chunks = x.chunk(max(1, x.size(0) // self.virtual_batch_size), dim=0)
        return torch.cat([self.bn(c) for c in chunks if c.size(0) > 1 or not self.training], dim=0) if len(chunks) > 1 else self.bn(x)


class GLUBlock(nn.Module):
    def __init__(self, in_dim: int, out_dim: int, virtual_batch_size: int = 64) -> None:
        super().__init__()
        self.fc = nn.Linear(in_dim, out_dim * 2, bias=False)
        self.bn = GhostBatchNorm(out_dim * 2, virtual_batch_size=virtual_batch_size)
        self.out_dim = out_dim

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.bn(self.fc(x))
        return h[:, : self.out_dim] * torch.sigmoid(h[:, self.out_dim :])


class FeatureTransformer(nn.Module):
    def __init__(
        self,
        in_dim: int,
        out_dim: int,
        shared_blocks: nn.ModuleList,
        n_independent: int = 2,
        virtual_batch_size: int = 64,
    ) -> None:
        super().__init__()
        self.shared_blocks = shared_blocks
        self.independent = nn.ModuleList()
        cur_dim = in_dim if len(shared_blocks) == 0 else out_dim
        for idx in range(n_independent):
            block_in = in_dim if (idx == 0 and len(shared_blocks) == 0) else out_dim
            self.independent.append(GLUBlock(block_in, out_dim, virtual_batch_size=virtual_batch_size))
        self.scale = 0.5 ** 0.5

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = x
        for i, block in enumerate(self.shared_blocks):
            out = block(h)
            h = (h + out) * self.scale if i > 0 and h.size(-1) == out.size(-1) else out
        for block in self.independent:
            out = block(h)
            h = (h + out) * self.scale if h.size(-1) == out.size(-1) else out
        return h


class AttentiveTransformer(nn.Module):
    def __init__(self, in_dim: int, feature_dim: int, virtual_batch_size: int = 64) -> None:
        super().__init__()
        self.fc = nn.Linear(in_dim, feature_dim, bias=False)
        self.bn = GhostBatchNorm(feature_dim, virtual_batch_size=virtual_batch_size)
        self.sparsemax = Sparsemax()

    def forward(self, priors: torch.Tensor, processed_features: torch.Tensor) -> torch.Tensor:
        x = self.bn(self.fc(processed_features))
        return self.sparsemax(x * priors)


class TabularTabNet(nn.Module):
    """
    Native PyTorch implementation of TabNet (Arik & Pfister, 2021) for structured tabular data.
    Produces both task predictions and interpretable sequential attention masks.
    """

    def __init__(
        self,
        input_dim: int,
        output_dim: int = 1,
        n_d: int = 24,
        n_a: int = 24,
        n_steps: int = 3,
        gamma: float = 1.3,
        virtual_batch_size: int = 64,
    ) -> None:
        super().__init__()
        self.input_dim = input_dim
        self.n_d = n_d
        self.n_a = n_a
        self.n_steps = n_steps
        self.gamma = gamma
        self.eps = 1e-12

        self.initial_bn = nn.BatchNorm1d(input_dim)
        total_dim = n_d + n_a
        self.shared_blocks = nn.ModuleList(
            [
                GLUBlock(input_dim, total_dim, virtual_batch_size=virtual_batch_size),
                GLUBlock(total_dim, total_dim, virtual_batch_size=virtual_batch_size),
            ]
        )
        self.initial_splitter = FeatureTransformer(
            input_dim, total_dim, self.shared_blocks, n_independent=1, virtual_batch_size=virtual_batch_size
        )

        self.feat_transformers = nn.ModuleList()
        self.att_transformers = nn.ModuleList()
        for _ in range(n_steps):
            self.feat_transformers.append(
                FeatureTransformer(
                    input_dim, total_dim, self.shared_blocks, n_independent=2, virtual_batch_size=virtual_batch_size
                )
            )
            self.att_transformers.append(
                AttentiveTransformer(n_a, input_dim, virtual_batch_size=virtual_batch_size)
            )

        self.head = nn.Linear(n_d, output_dim, bias=False)

    def forward_with_masks(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        x_bn = self.initial_bn(x)
        prior = torch.ones_like(x_bn)
        M_explain = torch.zeros_like(x_bn)
        out_agg = torch.zeros(x.size(0), self.n_d, device=x.device)
        sparsity_loss = torch.tensor(0.0, device=x.device)

        att_in = self.initial_splitter(x_bn)[:, self.n_d :]

        for step in range(self.n_steps):
            mask = self.att_transformers[step](prior, att_in)
            prior = prior * (self.gamma - mask)
            sparsity_loss = sparsity_loss + torch.mean(
                torch.sum(-mask * torch.log(mask + self.eps), dim=1)
            ) / self.n_steps

            masked_x = mask * x_bn
            step_out = self.feat_transformers[step](masked_x)
            d_out = F.relu(step_out[:, : self.n_d])
            out_agg = out_agg + d_out
            att_in = step_out[:, self.n_d :]

            step_importance = torch.sum(d_out, dim=1, keepdim=True)
            M_explain = M_explain + mask * step_importance

        logits = self.head(out_agg)
        return logits, sparsity_loss, M_explain

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        logits, _, _ = self.forward_with_masks(x)
        return logits

