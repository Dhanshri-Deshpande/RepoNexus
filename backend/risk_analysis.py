import os
from git import Repo

def calculate_hotspots(repo_path: str):
    """
    Analyzes the git history of a repository to identify risk hotspots.
    """
    if not os.path.exists(repo_path) or not os.path.exists(os.path.join(repo_path, ".git")):
        raise ValueError(f"Valid git repository not found at {repo_path}")

    repo = Repo(repo_path)
    
    # Dictionaries to keep track of metrics per file
    file_changes = {}       # How many times a file was changed
    file_authors = {}       # Set of unique authors who touched the file
    file_bugfixes = {}      # How many bugfix commits touched this file

    bugfix_keywords = ["fix", "bug", "patch", "issue", "resolve", "hotfix"]

    # Iterate through all commits in the current branch (limited to 500 for testing speed)
    for commit in repo.iter_commits(max_count=500):
        author = commit.author.name
        message = commit.message.lower()
        is_bugfix = any(keyword in message for keyword in bugfix_keywords)

        # Look at the files changed in this commit
        for file_path in commit.stats.files.keys():
            # Initialize metrics for new files
            if file_path not in file_changes:
                file_changes[file_path] = 0
                file_authors[file_path] = set()
                file_bugfixes[file_path] = 0

            file_changes[file_path] += 1
            file_authors[file_path].add(author)
            
            if is_bugfix:
                file_bugfixes[file_path] += 1

    # Calculate final risk score for each file
    hotspots = []
    for file_path in file_changes.keys():
        changes = file_changes[file_path]
        authors_count = len(file_authors[file_path])
        bugfixes = file_bugfixes[file_path]

        # A simple risk heuristic:
        # 1 point for every change
        # 2 points for every unique developer touching the file (complexity of collaboration)
        # 5 points for every bug fix (past bugs predict future bugs)
        risk_score = (changes * 1) + (authors_count * 2) + (bugfixes * 5)

        # Categorize risk
        if risk_score > 50:
            risk_level = "HIGH"
        elif risk_score > 20:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        hotspots.append({
            "file": file_path,
            "changes": changes,
            "authors": authors_count,
            "bugfixes": bugfixes,
            "risk_score": risk_score,
            "risk_level": risk_level
        })

    # Sort by risk score (highest first)
    hotspots.sort(key=lambda x: x["risk_score"], reverse=True)
    return hotspots

if __name__ == "__main__":
    # Test script block
    script_dir = os.path.dirname(os.path.abspath(__file__))
    test_repo = os.path.join(script_dir, "repos", "1")
    
    try:
        results = calculate_hotspots(test_repo)
        print("--- HOTSPOT RISK ANALYSIS ---")
        print(f"{'File':<50} | {'Score':<5} | {'Level':<10} | {'Changes':<7} | {'Authors':<7} | {'BugFixes'}")
        print("-" * 105)
        
        # Print top 15 hotspots
        for h in results[:15]:
            print(f"{h['file']:<50} | {h['risk_score']:<5} | {h['risk_level']:<10} | {h['changes']:<7} | {h['authors']:<7} | {h['bugfixes']}")
            
    except Exception as e:
        print(f"Error: {e}")
