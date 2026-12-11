FROM python:3.11-slim

WORKDIR /app
COPY cricket_captain /app/cricket_captain

# Pre-download Cricsheet ball-by-ball data (ODC-By) and fit ratings once during image build
RUN python3 -c "from cricket_captain.tournament import cup_model; cup_model(); print('Cricsheet ratings cached!')"

EXPOSE 7860
CMD ["python3", "-m", "cricket_captain.space.server", "--host", "0.0.0.0", "--port", "7860"]
