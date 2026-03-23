from pydantic import BaseModel
from datetime import datetime


class ErrorLogResponse(BaseModel):
    id: str
    timestamp: datetime
    error_type: str
    error_message: str
    location: str
    traceback: str = ""
    additional_info: dict = {}


class ErrorListResponse(BaseModel):
    errors: list[ErrorLogResponse]
    total: int
    skip: int
    limit: int


class ErrorTypeCount(BaseModel):
    error_type: str
    count: int


class LocationCount(BaseModel):
    location: str
    count: int


class ErrorStatsResponse(BaseModel):
    total_errors: int
    errors_last_24h: int
    by_type: list[ErrorTypeCount]
    by_location: list[LocationCount]
