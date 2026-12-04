# Use an official Python runtime as a parent image
FROM python:3.11-slim

# Set the working directory in the container
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Litestream for database backups
ARG LITESTREAM_VERSION=0.3.13
ADD https://github.com/benbjohnson/litestream/releases/download/v${LITESTREAM_VERSION}/litestream-v${LITESTREAM_VERSION}-linux-amd64.tar.gz /tmp/litestream.tar.gz
RUN tar -C /usr/local/bin -xzf /tmp/litestream.tar.gz litestream && rm /tmp/litestream.tar.gz

# Copy the requirements file into the container
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the current directory contents into the container
COPY backend/ ./backend/
COPY litestream.yml start.sh /app/

# Create a non-root user and change permissions
RUN useradd -m -u 1000 app \
    && mkdir -p /tmp/matplotlib \
    && chmod +x /app/start.sh \
    && chown -R app:app /app /tmp/matplotlib

# Set Matplotlib cache dir to a writable temp directory
ENV MPLCONFIGDIR=/tmp/matplotlib

# Switch to the non-root user
USER app

# Command to run the application using the startup script
CMD ["/app/start.sh"]