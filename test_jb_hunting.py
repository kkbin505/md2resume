from job_finder import fetch_all_jobs
import json

profile = {
    "desired_roles": ["NVH CAE Engineer", "NVH Simulation Engineer","CAE Engineer"],
    "locations": ["USA", "Remote"]
}
jobs = fetch_all_jobs(profile)
print(f"Found {len(jobs)} jobs")
print("\nFirst 5 jobs:")
for i, job in enumerate(jobs[:5]):
    print(f"\n{i+1}. Title: {job.get('title', 'N/A')}")
    print(f"   Company: {job.get('company', 'N/A')}")
    print(f"   Location: {job.get('location', 'N/A')}")
    print(f"   URL: {job.get('job_url', 'N/A')}")