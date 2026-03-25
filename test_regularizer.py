from keyword_regularizer import regularizer

print("Testing Keyword Regularizer...")
print(f"FEA -> {regularizer.regularize('FEA')}")
print(f"Hypermesh -> {regularizer.regularize('Hypermesh')}")
print(f"Python -> {regularizer.regularize('Python')}")
print(f"Road Noise -> {regularizer.regularize('Road Noise')}")

print("\nTesting Match Check...")
print(f"Match(FEA, Hypermesh): {regularizer.is_match('FEA', 'Hypermesh')}")
print(f"Match(Python, Scripting): {regularizer.is_match('Python', 'Scripting')}")
print(f"Match(Abaqus, FEM): {regularizer.is_match('Abaqus', 'FEM')}")
