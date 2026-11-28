from typing import List
import torch
import torch.nn as nn


class DenoisingAutoencoder(nn.Module):
    """
    Denoising Autoencoder for tabular anomaly detection.
    Corrupts inputs with Gaussian noise during training and measures per-feature
    reconstruction squared error on clean inference inputs.
    """

    def __init__(
        self,
        input_dim: int,
        latent_dim: int = 8,
        hidden_dims: List[int] | None = None,
        noise_std: float = 0.15,
    ) -> None:
        super().__init__()
        self.input_dim = input_dim
        self.latent_dim = latent_dim
        self.noise_std = noise_std
        h_dims = hidden_dims or [max(16, input_dim * 2), max(12, input_dim)]

        enc_layers: List[nn.Module] = []
        cur = input_dim
        for h in h_dims:
            enc_layers.extend([nn.Linear(cur, h), nn.BatchNorm1d(h), nn.ReLU()])
            cur = h
        enc_layers.append(nn.Linear(cur, latent_dim))
        self.encoder = nn.Sequential(*enc_layers)

        dec_layers: List[nn.Module] = []
        cur = latent_dim
        for h in reversed(h_dims):
            dec_layers.extend([nn.Linear(cur, h), nn.BatchNorm1d(h), nn.ReLU()])
            cur = h
        dec_layers.append(nn.Linear(cur, input_dim))
        self.decoder = nn.Sequential(*dec_layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if self.training and self.noise_std > 0:
            x_in = x + torch.randn_like(x) * self.noise_std
        else:
            x_in = x
        z = self.encoder(x_in)
        return self.decoder(z)

    def reconstruction_errors(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        self.eval()
        with torch.no_grad():
            recon = self.decoder(self.encoder(x))
            sq_err = (x - recon) ** 2
            row_mse = torch.mean(sq_err, dim=1)
        return row_mse, sq_err

