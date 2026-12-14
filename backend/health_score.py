import os
from parser import parse_repository
from graph_builder import build_dependency_graph
from risk_analysis import calculate_hotspots

def calculate_health_score(repo_path: str):
    """
    Calculates the overall health score of a repository based on various metrics.
    Returns a score out of 100 and a breakdown of categories.
    """
    if not os.path.exists(repo_path):
        raise ValueError(f"Repository not found at {repo_path}")

    # 1. Gather Data
    parsed_files = parse_repository(repo_path)
    graph = build_dependency_graph(parsed_files)
    
    try:
        hotspots = calculate_hotspots(repo_path)
    except Exception as e:
        print(f"Warning: Could not calculate hotspots (Git history missing?): {e}")
        hotspots = []

    # 2. Analyze Architecture (Based on Graph)
    total_files = len(parsed_files)
    total_dependencies = len(graph.edges())
    
    # A good architecture has reasonable dependencies, not spaghetti code.
    # If average dependencies per file is very high, score goes down.
    avg_deps = total_dependencies / max(total_files, 1)
    architecture_score = max(0, 100 - (avg_deps * 5))
    architecture_score = min(100, architecture_score)

    # 3. Analyze Maintainability (Based on Hotspots)
    high_risk_files = sum(1 for h in hotspots if h["risk_level"] == "HIGH")
    medium_risk_files = sum(1 for h in hotspots if h["risk_level"] == "MEDIUM")
    
    # Penalize for having too many high/medium risk files relative to repo size
    risk_penalty = (high_risk_files * 5) + (medium_risk_files * 2)
    maintainability_score = max(0, 100 - (risk_penalty / max(total_files, 1) * 10))
    maintainability_score = min(100, maintainability_score)

    # 4. Code Quality & Security (Mocked heuristics for now)
    # In a full system, you would integrate SonarQube or Semgrep here.
    # We will estimate based on function counts and file sizes.
    total_functions = sum(len(f.get("functions", [])) for f in parsed_files)
    avg_funcs_per_file = total_functions / max(total_files, 1)
    
    # Too many functions per file reduces quality score (too complex)
    quality_score = max(0, 100 - (avg_funcs_per_file * 2))
    quality_score = min(100, quality_score)
    
    # Security is an estimate placeholder
    security_score = 85.0 
    
    # Dependencies health placeholder 
    dependencies_score = 90.0

    # 5. Calculate Overall Score
    weights = {
        "Architecture": 0.25,
        "Maintainability": 0.30,
        "Code Quality": 0.20,
        "Security": 0.15,
        "Dependencies": 0.10
    }
    
    overall_score = (
        (architecture_score * weights["Architecture"]) +
        (maintainability_score * weights["Maintainability"]) +
        (quality_score * weights["Code Quality"]) +
        (security_score * weights["Security"]) +
        (dependencies_score * weights["Dependencies"])
    )

    return {
        "overall_score": round(overall_score),
        "breakdown": {
            "Architecture": round(architecture_score),
            "Maintainability": round(maintainability_score),
            "Code Quality": round(quality_score),
            "Security": round(security_score),
            "Dependencies": round(dependencies_score)
        },
        "stats": {
            "total_files": total_files,
            "high_risk_hotspots": high_risk_files,
            "total_dependencies": total_dependencies
        },
        "hotspots": hotspots[:50]
    }

if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    test_repo = os.path.join(script_dir, "repos", "1")
    
    print("Calculating Repository Health Score...")
    report = calculate_health_score(test_repo)
    
    print("\n==================================")
    print(f" OVERALL HEALTH SCORE: {report['overall_score']}/100")
    print("==================================")
    print("\n--- CATEGORY BREAKDOWN ---")
    for category, score in report['breakdown'].items():
        print(f" {category:<20}: {score}/100")
        
    print("\n--- QUICK STATS ---")
    print(f" Total Python Files: {report['stats']['total_files']}")
    print(f" High Risk Files   : {report['stats']['high_risk_hotspots']}")
    print(f" Dependency Edges  : {report['stats']['total_dependencies']}")
