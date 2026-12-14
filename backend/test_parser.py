from parser import parse_repository

all_data = parse_repository(
    "repos/1"
)

print(
    "Parsed Files:",
    len(all_data)
)

print(
    all_data[0]
)