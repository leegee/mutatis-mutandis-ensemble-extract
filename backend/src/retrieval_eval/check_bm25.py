import inspect

from retrieval_eval.adapters import BM25Retriever

print("BM25Retriever:", inspect.signature(BM25Retriever))

print("\nConstructor:")
print(inspect.getsource(BM25Retriever.__init__))

print("\nPublic methods:")
for name in dir(BM25Retriever):
    if not name.startswith("_"):
        member = getattr(BM25Retriever, name)
        if callable(member):
            try:
                print(name, inspect.signature(member))
            except (TypeError, ValueError):
                print(name)