import { expect, test } from "@playwright/test";

test("NexusOps End-to-End Enterprise Decision Workflow", async ({ page }) => {
  const uniq = Date.now();
  const email = `e2e_${uniq}@nexusops.io`;

  // 1. Register & Onboard
  await page.goto("/register");
  await page.getByPlaceholder("Ananya Sharma").fill("E2E Executive");
  await page.getByPlaceholder("Apex Dynamics Ltd").fill(`NexusOps E2E Corp ${uniq}`);
  await page.getByPlaceholder("ananya@apexdynamics.com").fill(email);
  await page.getByPlaceholder("••••••••").fill("SecurePass123!");
  await page.getByRole("button", { name: /Create Enterprise Account/i }).click();

  await expect(page).toHaveURL(/\/onboarding/, { timeout: 20_000 });
  await page.getByRole("button", { name: /Launch Executive Command Center/i }).click();

  // 2. Executive Dashboard shows calculated live KPIs
  await expect(page).toHaveURL(/\/dashboard/, { timeout: 45_000 });
  await expect(page.getByText("Executive Intelligence Dashboard")).toBeVisible();
  await expect(page.getByText("1. Total Revenue")).toBeVisible();
  await expect(page.getByText("10. Revenue Leakage")).toBeVisible();

  // 3. Data Workspace & Data Quality Center
  await page.getByRole("link", { name: "Data Workspace", exact: true }).click();
  await expect(page).toHaveURL(/\/data/);
  await expect(page.getByText("Enterprise Data Workspace")).toBeVisible();

  await page.getByRole("link", { name: "Data Quality Center", exact: true }).click();
  await expect(page).toHaveURL(/\/data-quality/);
  await expect(page.getByText("Data Quality Score")).toBeVisible();

  // 4. Exploratory Analytics
  await page.getByRole("link", { name: "Exploratory Analytics", exact: true }).click();
  await expect(page).toHaveURL(/\/eda/);
  await expect(page.getByText("Descriptive Statistics & Outlier Summary")).toBeVisible();

  // 5. Machine Learning Lab -> Train XGBoost Churn Model
  await page.getByRole("link", { name: "Machine Learning Lab", exact: true }).click();
  await expect(page).toHaveURL(/\/ml-lab/);
  await page.getByRole("button", { name: /Train & Evaluate Model/i }).click();
  await expect(page.getByText("Top Feature Importances")).toBeVisible({ timeout: 30_000 });

  // 6. Deep Learning Lab -> Train PyTorch MLP
  await page.getByRole("link", { name: "Deep Learning Lab", exact: true }).click();
  await expect(page).toHaveURL(/\/dl-lab/);
  await page.getByRole("button", { name: /Train PyTorch Network/i }).click();
  await expect(page.getByText("Epoch Training vs. Validation Loss")).toBeVisible({ timeout: 30_000 });

  // 7. Model Explainability (SHAP)
  await page.getByRole("link", { name: "Model Explainability", exact: true }).click();
  await expect(page).toHaveURL(/\/explainability/);
  await page.getByRole("button", { name: /Compute SHAP Explanations/i }).click();
  await expect(page.getByText(/Global Feature Importance/i)).toBeVisible({ timeout: 30_000 });

  // 8. Decision Optimization (OR-Tools)
  await page.getByRole("link", { name: "Decision Optimization", exact: true }).click();
  await expect(page).toHaveURL(/\/optimization/);
  await page.getByRole("button", { name: /Run Optimization Solver/i }).click();
  await expect(page.getByText("OPTIMAL", { exact: true }).first()).toBeVisible({ timeout: 20_000 });

  // 9. Scenario Simulator
  await page.getByRole("link", { name: "Scenario Simulator", exact: true }).click();
  await expect(page).toHaveURL(/\/simulator/);
  await page.getByRole("button", { name: /Run What-If Simulation/i }).click();
  await expect(page.getByText("Simulated Profit")).toBeVisible({ timeout: 20_000 });

  // 10. Business Reports
  await page.getByRole("link", { name: "Business Reports", exact: true }).click();
  await expect(page).toHaveURL(/\/reports/);
  await page.getByRole("button", { name: /Generate Report/i }).click();
  await expect(page.getByRole("button", { name: "PDF" }).first()).toBeVisible({ timeout: 20_000 });
});

