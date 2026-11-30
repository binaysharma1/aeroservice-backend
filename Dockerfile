FROM python:3.12-slim

#Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/


#copy application to the container
COPY . /app


#install dependencies
WORKDIR /app
RUN uv sync --frozen --no-cache

#run the  application
CMD ["/app/.venv/bin/fastapi","run","main.py", "--host","0.0.0.0", "--port","80"]



#cmd to build dockerimage : docker build -t fastapi-app .
#cmd to run dockerimage : docker run -p 8000:80 fastapi-app