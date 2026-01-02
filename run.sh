#!/bin/bash

# Appian AI Doc Chat - Run script for local development

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

VENV_DIR="venv"
DATA_DIR="data"
PID_FILE="$DATA_DIR/app.pid"

# Function to print colored messages
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to check if virtual environment exists
check_venv() {
    if [ ! -d "$VENV_DIR" ]; then
        print_info "Virtual environment not found. Creating..."
        python3 -m venv "$VENV_DIR"
        print_info "Activating virtual environment..."
        source "$VENV_DIR/bin/activate"
        print_info "Installing dependencies..."
        pip install --upgrade pip
        pip install -r requirements.txt
        print_info "Virtual environment setup complete!"
    else
        print_info "Activating virtual environment..."
        source "$VENV_DIR/bin/activate"
    fi
}

# Function to check if .env exists
check_env() {
    if [ ! -f ".env" ]; then
        print_warn ".env file not found!"
        print_info "Copying .env.example to .env..."
        cp .env.example .env
        print_warn "Please edit .env file with your actual configuration before starting the server."
        exit 1
    fi
}

# Function to create data directory
ensure_data_dir() {
    if [ ! -d "$DATA_DIR" ]; then
        print_info "Creating data directory..."
        mkdir -p "$DATA_DIR"
    fi
}

# Function to start the server
start_server() {
    print_info "Starting Appian AI Doc Chat backend..."

    check_venv
    check_env
    ensure_data_dir

    # Check if already running
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        if ps -p "$PID" > /dev/null 2>&1; then
            print_warn "Server is already running (PID: $PID)"
            exit 1
        else
            print_warn "Removing stale PID file..."
            rm "$PID_FILE"
        fi
    fi

    # Start server in background
    nohup python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > "$DATA_DIR/server.log" 2>&1 &
    echo $! > "$PID_FILE"

    print_info "Server started successfully! (PID: $(cat $PID_FILE))"
    print_info "Server running at: http://localhost:8000"
    print_info "API docs available at: http://localhost:8000/docs"
    print_info "Logs: tail -f $DATA_DIR/server.log"
}

# Function to stop the server
stop_server() {
    print_info "Stopping Appian AI Doc Chat backend..."

    if [ ! -f "$PID_FILE" ]; then
        print_warn "Server is not running (no PID file found)"
        exit 1
    fi

    PID=$(cat "$PID_FILE")

    if ps -p "$PID" > /dev/null 2>&1; then
        kill "$PID"
        rm "$PID_FILE"
        print_info "Server stopped successfully!"
    else
        print_warn "Server is not running (PID: $PID not found)"
        rm "$PID_FILE"
    fi
}

# Function to show logs
show_logs() {
    if [ -f "$DATA_DIR/server.log" ]; then
        tail -f "$DATA_DIR/server.log"
    else
        print_error "Log file not found: $DATA_DIR/server.log"
        exit 1
    fi
}

# Function to check server status
check_status() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        if ps -p "$PID" > /dev/null 2>&1; then
            print_info "Server is running (PID: $PID)"
            print_info "Server URL: http://localhost:8000"
        else
            print_warn "Server is not running (stale PID file)"
        fi
    else
        print_warn "Server is not running"
    fi
}

# Function to run in foreground (for development)
run_dev() {
    print_info "Running server in development mode (foreground)..."

    check_venv
    check_env
    ensure_data_dir

    python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
}

# Main script
case "$1" in
    start)
        start_server
        ;;
    stop)
        stop_server
        ;;
    restart)
        stop_server
        sleep 2
        start_server
        ;;
    logs)
        show_logs
        ;;
    status)
        check_status
        ;;
    dev)
        run_dev
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|logs|status|dev}"
        echo ""
        echo "Commands:"
        echo "  start   - Start the server in background"
        echo "  stop    - Stop the server"
        echo "  restart - Restart the server"
        echo "  logs    - Show server logs (tail -f)"
        echo "  status  - Check server status"
        echo "  dev     - Run server in foreground with auto-reload (development mode)"
        exit 1
esac

exit 0
