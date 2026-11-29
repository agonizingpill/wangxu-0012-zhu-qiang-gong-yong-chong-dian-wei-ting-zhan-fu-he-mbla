"""Mount the occupancy, meter review and fee dispute API modules."""
from fastapi import APIRouter

from domain import billing_routes, meter_routes, occupancy_routes

router = APIRouter()
for subrouter in (occupancy_routes.router, meter_routes.router, billing_routes.router):
    router.include_router(subrouter)
