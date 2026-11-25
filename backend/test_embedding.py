from app.services.embedding_service import EmbeddingService

vector = EmbeddingService.embed_text(
    "Deep Residual Learning for Image Recognition"
)

print(f"Vector Length: {len(vector)}")

print(vector[:10])