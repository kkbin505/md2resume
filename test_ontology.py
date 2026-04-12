import sys
sys.path.insert(0, 'd:/LiZhen/Github/md2resume')
from tailor_resume import regularizer, is_match, match_sets, normalize

print("=== Ontology bridge tests ===")
pairs = [
    ("ansys workbench", "nastran"),       # Both FEA → should match via 'fem'
    ("ansys workbench", "hypermesh"),     # Both FEA → should match via 'fem'
    ("hyperview",       "hypermesh"),     # Both HyperWorks → should match via 'hyperworks'
    ("structural analysis", "structural dynamics"),  # should match via canonical
    ("harmonic analysis", "vibration analysis"),    # should match via 'dynamics'
    ("random vibration", "vibration analysis"),     # should match via 'dynamics'
    ("durability analysis", "fatigue analysis"),    # should match via 'durability'
    ("design optimization", "topology optimization"), # should match via 'optimization'
    ("design of experiments", "dfss"),              # should match via process
    ("lightweight design", "topology optimization"), # should match via 'optimization'
    ("glyphworks", "nvhd"),                         # both nvh_tools
    ("adams", "nastran"),                           # different canonical, no match expected
    ("fem", "nastran"),                             # classic match
]

for jd, cv in pairs:
    result = is_match(jd, cv)
    rjd = regularizer.regularize(jd)
    rcv = regularizer.regularize(cv)
    mark = "OK" if result else "XX"
    print(f"  [{mark}] is_match('{jd}', '{cv}') -> canonical: '{rjd}' vs '{rcv}'")

print("\n=== CV pool simulation ===")
cv_pool = ['full vehicle nvh', 'structural dynamics', 'fem', 'topology optimization',
           'tpa', 'modal', 'noise', 'vibration analysis', 'cae modeling',
           'hypermesh', 'optistruct', 'nastran', 'abaqus', 'nvhd', 'solidworks',
           'catia', 'fusion 360', 'python', 'matlab', 'vba', 'c/c++',
           'design of experiments', 'dfss']

jd_must = ['fem', 'structural analysis', 'durability analysis', 'modal', 'harmonic analysis',
           'random vibration', 'fatigue analysis', 'lightweight design', 'design optimization',
           'design of experiments']
jd_tools = ['fem', 'ansys workbench', 'hyperview', 'glyphworks', 'adams']

result = match_sets(jd_must, cv_pool)
print(f"Must matched ({len(result['matched'])}/{len(jd_must)}): {result['matched']}")
print(f"Must missing: {result['missing']}")

result_t = match_sets(jd_tools, cv_pool)
print(f"\nTools matched ({len(result_t['matched'])}/{len(jd_tools)}): {result_t['matched']}")
print(f"Tools missing: {result_t['missing']}")

must_score = len(result['matched']) / len(jd_must)
tool_score = len(result_t['matched']) / len(jd_tools)
score = (must_score * 0.7 + tool_score * 0.2) * 100
print(f"\nEstimated ATS score: {score:.1f}/100")
