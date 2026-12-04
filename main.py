from fastapi import FastAPI


app = FastAPI(title="Aeroservice API")


@app.get("/")
def read_root() -> dict[str, str]:
    return {"message": "Aeroservice API is running"}
