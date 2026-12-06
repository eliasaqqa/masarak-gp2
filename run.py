"""Start the Masarak web app:  python run.py   (or: flask --app run run --debug)"""
from masarak import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
