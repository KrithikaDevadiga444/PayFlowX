import os
import time
import random
from flask import Flask, jsonify, request, g
from database.db import init_db, close_db

def create_app(test_config=None):
    """
    Factory function to create and configure the Flask application.
    """
    app = Flask(__name__, instance_relative_config=True)
    
    # Configure Application Defaults
    app.config.from_mapping(
        SECRET_KEY=os.environ.get('SECRET_KEY', 'payflowx_dev_secret_key_9918'),
        JWT_SECRET=os.environ.get('JWT_SECRET', 'payflowx_jwt_secret_12345'),
        DATABASE=os.path.join(app.instance_path, 'payflowx.db'),
    )

    if test_config is None:
        # Load the instance config, if it exists, when not testing
        app.config.from_pyfile('config.py', silent=True)
    else:
        # Load the test config if passed in
        app.config.from_mapping(test_config)

    # Ensure the instance folder exists
    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass

    # Initialize Database Schema & Register Teardown Context
    with app.app_context():
        init_db(app)

    # -------------------------------------------------------------
    # MIDDLEWARE: Latency Simulation & Custom Rate Limiting
    # -------------------------------------------------------------
    
    # Simple In-Memory Rate Limiter store: { ip: [timestamp1, timestamp2, ...] }
    RATE_LIMIT_WINDOW = 60 # seconds
    RATE_LIMIT_MAX_REQUESTS = 100 # requests per minute
    ip_request_history = {}

    @app.before_request
    def rate_limiting_middleware():
        """
        Simple, production-grade custom rate limiting middleware.
        Filters by client IP and tracks request timestamps within a 60-second window.
        """
        # Skip rate limiting for root or static check endpoints
        if request.path == '/' or request.path == '/health':
            return
            
        ip = request.headers.get('X-Forwarded-For', request.remote_addr)
        now = time.time()
        
        # Clean up history for the client IP to remove expired requests
        if ip in ip_request_history:
            ip_request_history[ip] = [t for t in ip_request_history[ip] if now - t < RATE_LIMIT_WINDOW]
        else:
            ip_request_history[ip] = []
            
        # Check limit
        if len(ip_request_history[ip]) >= RATE_LIMIT_MAX_REQUESTS:
            return jsonify({
                "error": "RATE_LIMIT_EXCEEDED",
                "message": f"Too many requests. Limit is {RATE_LIMIT_MAX_REQUESTS} requests per minute.",
                "retry_after_seconds": int(RATE_LIMIT_WINDOW - (now - ip_request_history[ip][0]))
            }), 429
            
        # Log this request timestamp
        ip_request_history[ip].append(now)

    @app.before_request
    def latency_simulation_middleware():
        """
        Mock latency simulation to make payment processing realistic.
        Simulates payment gateway delay of 100ms to 800ms if 'X-Simulate-Latency' header is set.
        """
        simulate_latency = request.headers.get('X-Simulate-Latency', 'false').lower() == 'true'
        if simulate_latency and request.path.startswith('/api/v1/payments'):
            delay = random.uniform(0.1, 0.8) # 100ms to 800ms
            time.sleep(delay)

    # -------------------------------------------------------------
    # API ROUTE BLUEPRINTS REGISTRATION (Created incrementally next)
    # -------------------------------------------------------------
    from routes.auth_routes import auth_bp
    from routes.payment_routes import payment_bp
    from routes.webhook_routes import webhook_bp
    from routes.analytics_routes import analytics_bp

    app.register_blueprint(auth_bp, url_prefix='/api/v1/auth')
    app.register_blueprint(payment_bp, url_prefix='/api/v1/payments')
    app.register_blueprint(webhook_bp, url_prefix='/api/v1/webhooks')
    app.register_blueprint(analytics_bp, url_prefix='/api/v1/analytics')

    # Root endpoint for health check and api discovery
    @app.route('/')
    def root():
        return jsonify({
            "project": "PayFlowX – Mock Payment Gateway & Transaction Simulation API",
            "version": "2.0.0",
            "status": "online",
            "documentation": "Check /api/v1/docs for full API specification",
            "engineers_showcase": "Backend / QA SDE Intern portfolio"
        }), 200

    @app.route('/health')
    def health():
        return jsonify({"status": "healthy", "timestamp": time.time()}), 200

    @app.route('/api/v1/docs')
    def api_docs():
        from utils.api_docs import API_DOCS
        return jsonify(API_DOCS), 200

    # -------------------------------------------------------------
    # GLOBAL ERROR HANDLERS
    # -------------------------------------------------------------
    from utils.errors import InvalidTransitionError

    @app.errorhandler(InvalidTransitionError)
    def invalid_transition(error):
        return jsonify({
            "error": "INVALID_TRANSITION",
            "message": str(error)
        }), 400

    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({
            "error": "BAD_REQUEST",
            "message": error.description or "The server could not understand the request due to invalid syntax."
        }), 400

    @app.errorhandler(401)
    def unauthorized(error):
        return jsonify({
            "error": "UNAUTHORIZED",
            "message": error.description or "Authentication is required and has failed or has not yet been provided."
        }), 401

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({
            "error": "NOT_FOUND",
            "message": error.description or "The requested resource could not be found."
        }), 404

    @app.errorhandler(409)
    def conflict(error):
        return jsonify({
            "error": "CONFLICT",
            "message": error.description or "The request conflicts with the current state of the resource."
        }), 409

    @app.errorhandler(429)
    def too_many_requests(error):
        return jsonify({
            "error": "TOO_MANY_REQUESTS",
            "message": error.description or "Rate limit exceeded."
        }), 429

    @app.errorhandler(500)
    def internal_server_error(error):
        app.logger.error(f"Server Error: {error}")
        return jsonify({
            "error": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred on the server. Please try again later."
        }), 500

    return app

if __name__ == '__main__':
    app = create_app()
    app.run(host='0.0.0.0', port=5000, debug=True)
