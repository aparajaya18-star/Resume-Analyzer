"""Validate the local corpus and build the same in-memory index as the app."""
from rag.database import get_index

if __name__ == "__main__":
    collection, topics = get_index()
    print(f"{collection.name}: {collection.count()} passages, {len(topics)} concepts")
