import re
from typing import Dict, Any

def validate_readme(readme_content: str, intelligence: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validates the generated README against the extracted repository intelligence.
    Returns a dictionary with 'passed' (bool) and 'errors' (list of strings).
    """
    errors = []
    
    # 0. Check for AI refusals or empty generation
    if len(readme_content) < 250:
        errors.append("The generated README is suspiciously short. You must generate a full-length Markdown document based on the provided JSON intelligence.")
        
    refusals = ["i'm sorry", "i am sorry", "i cannot", "i don't have access", "as an ai", "as a documentation engine"]
    for refusal in refusals:
        if refusal in readme_content.lower():
            errors.append(f"AI Refusal detected ('{refusal}'). You must generate the README using the JSON intelligence provided.")
            
    # 1. Check for fabricated buzzwords without backing evidence
    suspicious_phrases = [
        "highly scalable", "enterprise-grade", "production-ready", 
        "secure by design", "99.9% accuracy"
    ]
    
    for phrase in suspicious_phrases:
        if phrase in readme_content.lower() and phrase not in "".join(intelligence.get("features", [])).lower():
            errors.append(f"Suspicious unverified claim detected: '{phrase}'. Please remove unless explicitly supported.")

    # 2. Verify mentioned files actually exist
    # Look for inline code snippets that look like filenames, e.g., `src/App.jsx`
    mentioned_files = re.findall(r'`([a-zA-Z0-9_/\-\.]+\.[a-zA-Z0-9]+)`', readme_content)
    project_structure = intelligence.get("project_structure", [])
    
    for mf in mentioned_files:
        # Ignore common non-file code snippets or very short ones
        if len(mf) < 5 or " " in mf:
            continue
        # Also ignore commands like `npm install`
        if mf.startswith('npm') or mf.startswith('pip') or mf.startswith('docker'):
            continue
            
        # Check if the file exists anywhere in the path
        found = any(mf in f for f in project_structure)
        if not found and mf not in ['README.md', 'package.json', 'requirements.txt']:
            errors.append(f"Documented file `{mf}` was not found in the actual repository structure. Do not invent files.")

    # 3. Verify API endpoints
    # Look for documented paths like `/api/v1/something`
    mentioned_paths = re.findall(r'`(/api/[a-zA-Z0-9_/\-]+)`', readme_content)
    actual_endpoints = [ep['path'] for ep in intelligence.get("api_endpoints", [])]
    
    for mp in mentioned_paths:
        if not any(mp in actual for actual in actual_endpoints):
            errors.append(f"Documented API endpoint `{mp}` was not found in the repository. Do not invent endpoints.")

    # 4. Verify Dependencies
    # Very basic check: if they mention "MongoDB" but we didn't detect it
    tech_stack_mentions = ['MongoDB', 'PostgreSQL', 'Redis', 'Django']
    actual_frameworks = [f.lower() for f in intelligence.get("frameworks", [])]
    actual_db = intelligence.get("database", {}).get("type", "").lower()
    actual_deps = [d.lower() for d in intelligence.get("dependencies", [])]
    
    for tech in tech_stack_mentions:
        if tech.lower() in readme_content.lower():
            if tech.lower() not in actual_frameworks and tech.lower() not in actual_db and tech.lower() not in actual_deps:
                errors.append(f"The technology '{tech}' is mentioned but was not detected in the project dependencies or configuration.")

    passed = len(errors) == 0
    return {
        "passed": passed,
        "errors": errors
    }
