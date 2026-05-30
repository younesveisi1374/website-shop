import os

from shop import create_app

app = create_app()


if __name__ == "__main__":
    debug = (os.environ.get("FLASK_DEBUG") or "1").strip() == "1"
    app.run(debug=debug)
