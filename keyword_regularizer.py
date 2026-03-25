import os
import re
import json
import ast

class KeywordRegularizer:
    """
    Module for semantic regularization of keywords based on an ontology.
    It maps various technical terms to their canonical base forms.
    """
    
    def __init__(self, ontology_path='Keyword.json'):
        self.ontology_path = ontology_path
        self.ontology = self._load_ontology()
        self.synonym_map = self._build_synonym_map()

    def _load_ontology(self):
        """Loads the ontology from the specified JSON/Python file."""
        if not os.path.exists(self.ontology_path):
            print(f"Warning: Ontology file {self.ontology_path} not found.")
            return {}
            
        try:
            with open(self.ontology_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Clean up the content to extract the dictionary
            # Remove "ATS_ONTOLOGY = " prefix if it exists
            content = re.sub(r'^\s*ATS_ONTOLOGY\s*=\s*', '', content)
            content = content.strip().rstrip(';')
            
            try:
                # Try standard JSON first
                return json.loads(content)
            except json.JSONDecodeError:
                # Fallback to Python literal evaluation for files with trailing commas/single quotes
                return ast.literal_eval(content)
        except Exception as e:
            print(f"Error loading ontology: {e}")
            return {}

    def _build_synonym_map(self):
        """
        Builds a flat mapping from every keyword (base & expand) to a canonical key.
        The canonical key is the category name (e.g., 'FEM', 'noise').
        """
        mapping = {}
        
        def process_category(data, parent_key=""):
            if isinstance(data, dict):
                if "base" in data and "expand" in data:
                    # Found a leaf node with mapping
                    # We use the parent_key as the canonical category name
                    canonical_name = parent_key.lower()
                    for word in data.get("base", []):
                        mapping[self._normalize(word)] = canonical_name
                    for word in data.get("expand", []):
                        mapping[self._normalize(word)] = canonical_name
                else:
                    # Nested category, recurse
                    for key, value in data.items():
                        process_category(value, key)
        
        process_category(self.ontology)
        return mapping

    def _normalize(self, text):
        """Standard normalization for keyword matching."""
        if not text:
            return ""
        text = text.lower().strip()
        # Replace dashes/slashes with spaces for better matching
        text = re.sub(r"[-_/]", " ", text)
        # Remove special characters
        text = re.sub(r"[^a-z0-9\s]", "", text)
        # Collapse multiple spaces
        text = re.sub(r"\s+", " ", text)
        return text

    def regularize(self, keyword):
        """
        Maps a given keyword to its canonical form if it exists in the ontology.
        Returns the original normalized keyword if no mapping is found.
        """
        normalized = self._normalize(keyword)
        return self.synonym_map.get(normalized, normalized)

    def is_match(self, kw1, kw2):
        """Checks if two keywords are semantically equivalent."""
        reg1 = self.regularize(kw1)
        reg2 = self.regularize(kw2)
        
        if reg1 == reg2:
            return True
            
        # Fallback to partial containment if one is not in ontology
        norm1 = self._normalize(kw1)
        norm2 = self._normalize(kw2)
        if norm1 and norm2:
            if norm1 in norm2 or norm2 in norm1:
                return True
                
        return False

    def regularize_list(self, keywords):
        """Regularizes a list of keywords and deduplicates."""
        if not keywords:
            return []
        regularized = [self.regularize(kw) for kw in keywords]
        # De-duplicate while preserving order
        seen = set()
        result = []
        for item in regularized:
            if item not in seen:
                result.append(item)
                seen.add(item)
        return result

# Singleton instance for easy access
regularizer = KeywordRegularizer()
