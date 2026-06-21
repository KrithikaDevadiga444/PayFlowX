from flask import Blueprint, jsonify, g
from services.auth_service import require_jwt, require_jwt_or_merchant_key
from services.analytics_service import AnalyticsService

analytics_bp = Blueprint('analytics', __name__)

@analytics_bp.route('/dashboard', methods=['GET'])
@require_jwt
def get_dashboard_data():
    """
    Returns aggregated KPI sales metrics, payment methods breakdowns, 
    daily processing charts, and recent transaction history.
    Secured by dashboard JWT.
    """
    dashboard_data = AnalyticsService.get_merchant_dashboard(g.user["id"])
    return jsonify(dashboard_data), 200

@analytics_bp.route('/summary', methods=['GET'])
@require_jwt_or_merchant_key
def get_summary_data():
    """
    Returns high-level summary KPI metrics.
    Secured by JWT or Merchant Key.
    """
    summary_data = AnalyticsService.get_merchant_summary(g.user["id"])
    return jsonify(summary_data), 200
