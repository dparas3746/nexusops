from typing import Literal, Optional
from pydantic import BaseModel, Field


class LoadDemoRequest(BaseModel):
    demo_type: Literal["enterprise_retail", "olist_ecommerce"] = "enterprise_retail"
    workspace_id: Optional[str] = None


class CleanDatasetRequest(BaseModel):
    remove_duplicates: bool = True
    handle_missing: Literal["impute", "drop", "none"] = "impute"
    standardize_categories: bool = True
    handle_outliers: Literal["clip", "drop", "none"] = "clip"
    handle_invalid: Literal["fix_or_drop", "none"] = "fix_or_drop"

