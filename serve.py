import os
from waitress import serve
from app import application, MAX_REQUEST

if __name__ == '__main__':
    serve(application, host='0.0.0.0', port=int(os.environ.get('PORT', '8080')),
          threads=2, connection_limit=32, channel_timeout=60,
          max_request_body_size=MAX_REQUEST, expose_tracebacks=False)
