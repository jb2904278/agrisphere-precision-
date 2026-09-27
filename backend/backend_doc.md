# Setup
## 1. Create a virtual environment and install dependencies (one time only)
```powershell
cd NNAA-Group-08
python -m venv .venv
.venv\Scripts\Activate.ps1
cd backend
pip install -r requirements.txt
```

## 2. Use a fresh SQLite demo database (keeps your real Postgres untouched)
```powershell
`$env:DATABASE_URL="sqlite:///./demo.db"`
```

## 3. Register a demo probe (token = demo-token)
```powershell
python -c "from app.database import Base, engine, SessionLocal; from app.models import SensorDevice; from app.auth import hash_token; Base.metadata.create_all(engine); db=SessionLocal(); db.add(SensorDevice(device_id='probe-001', field_id='field-A', bearer_token_hash=hash_token('demo-token'))); db.commit()"`
```
## 4. Start the server
```powershell
uvicorn app.main:app --reload`
```
# Live Demo in Swagger UI
open http://localhost:8000/docs in your browser and walk through the acceptance criteria

# Test
use a new terminal
```powershell

D:\NAA-Group-08 .venv\Scripts\Activate.ps1
$env:DATABASE_URL="sqlite:///./test.db"
cd backend
pytest tests/test_telemetry.py -v

```