import os
import pytest
from analyzer.repository_intelligence import extract_intelligence
from documentation.readme_validator import validate_readme

def test_repository_intelligence():
    # We will test against the backend directory itself!
    repo_path = os.path.abspath(os.path.dirname(__file__))
    
    intelligence = extract_intelligence(repo_path)
    
    assert intelligence["project_name"] == "backend"
    assert "Python" in intelligence["languages"]
    assert "FastAPI" in intelligence["frameworks"]
    assert len(intelligence["project_structure"]) > 0
    assert any("app.py" in ep for ep in intelligence["entry_points"])

def test_readme_validation_passes():
    intelligence = {
        "features": ["AI Integration", "Graph Analysis"],
        "project_structure": ["src/app.py", "requirements.txt"],
        "api_endpoints": [{"path": "/api/test", "method": "GET"}],
        "frameworks": ["FastAPI"],
        "dependencies": ["networkx"],
        "database": {"type": "PostgreSQL"}
    }
    
    valid_readme = """
    # My Project
    This is a FastAPI project with AI Integration.
    It uses PostgreSQL.
    
    Files: `src/app.py`
    API: `/api/test`
    """
    
    result = validate_readme(valid_readme, intelligence)
    assert result["passed"] is True
    assert len(result["errors"]) == 0

def test_readme_validation_fails_hallucinations():
    intelligence = {
        "features": [],
        "project_structure": ["src/app.py"],
        "api_endpoints": [{"path": "/api/test", "method": "GET"}],
        "frameworks": ["FastAPI"],
        "dependencies": [],
        "database": {"type": ""}
    }
    
    invalid_readme = """
    # Fake Project
    This is highly scalable and production-ready!
    
    Files: `src/fake.js`
    API: `/api/fake`
    Tech: MongoDB is used here.
    """
    
    result = validate_readme(invalid_readme, intelligence)
    assert result["passed"] is False
    assert any("highly scalable" in e for e in result["errors"])
    assert any("src/fake.js" in e for e in result["errors"])
    assert any("/api/fake" in e for e in result["errors"])
    assert any("MongoDB" in e for e in result["errors"])
