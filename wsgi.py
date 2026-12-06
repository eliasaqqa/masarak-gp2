import os
import hmac

from run import app
from werkzeug.wrappers import Request, Response

app.config["SESSION_COOKIE_SECURE"] = True


def application(environ, start_response):
    password = os.getenv("DEMO_ACCESS_PASSWORD", "")

    if not password:
        return Response(
            "Deployment configuration incomplete.",
            status=503
        )(environ, start_response)

    auth = Request(environ).authorization

    valid = (
        auth is not None
        and auth.type == "basic"
        and auth.username == "masarak"
        and hmac.compare_digest(
            (auth.password or "").encode(),
            password.encode()
        )
    )

    if not valid:
        return Response(
            "Masarak GP2 - Private Demo",
            status=401,
            headers={
                "WWW-Authenticate": 'Basic realm="Masarak GP2"'
            }
        )(environ, start_response)

    return app(environ, start_response)