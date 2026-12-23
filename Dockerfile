FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --no-create-home app && chown -R app /srv
USER app
ENV PORT=8080
# A single process: messages are answered in order by one worker thread.
CMD exec gunicorn app:app --bind "0.0.0.0:$PORT" --workers 1 --threads 8
