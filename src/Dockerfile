FROM public.ecr.aws/lambda/python:3.13

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only /tmp can be written to in Lambda.
ENV HOME=/tmp XDG_CACHE_HOME=/tmp/cache DENO_DIR=/tmp/deno

COPY app.py .
CMD ["app.handler"]
