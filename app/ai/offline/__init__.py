"""NexHaat Omega-Class Advanced Offline AI package.

Exports all 17 modular offline intelligence services plus resource & model
registries. Pure stdlib at import time so every capability is testable without
Flask, SQLAlchemy, a GPU, or paid cloud AI APIs.
"""

from .capabilities import (
    DocumentIntelligenceEngine,
    LocalModelRegistry,
    OfflineCapabilityRegistry,
    OfflineCapabilitySpec,
    ResourceManager,
    SpeechIntelligenceEngine,
    WorkflowAutomationEngine,
)
from .languages import (
    LANGUAGE_REGISTRY,
    LanguageCapability,
    LanguageDetectionResult,
    TranslationEngine,
)
from .nlu import (
    IntentRecognitionEngine,
    NaturalLanguageUnderstandingEngine,
    OfflineNLUResult,
    ReasoningEngine,
    levenshtein_distance,
    similarity_ratio,
)
from .orchestrator import (
    AnswerQualityValidator,
    ConversationContextEngine,
    DatabaseIntelligenceEngine,
    HybridEscalationEngine,
    InventoryIntelligenceEngine,
    OfflineAIOrchestrator,
    OrderIntelligenceEngine,
    SellerIntelligenceEngine,
    SessionState,
    ShopIntelligenceEngine,
    offline_ai_orchestrator,
)
from .search_and_recs import (
    KNOWLEDGE_VERSION,
    LocalKnowledgeEngine,
    ProductIntelligenceEngine,
    RecommendationEngine,
)

__all__ = [
    "KNOWLEDGE_VERSION",
    "LANGUAGE_REGISTRY",
    "AnswerQualityValidator",
    "ConversationContextEngine",
    "DatabaseIntelligenceEngine",
    "DocumentIntelligenceEngine",
    "HybridEscalationEngine",
    "IntentRecognitionEngine",
    "InventoryIntelligenceEngine",
    "LanguageCapability",
    "LanguageDetectionResult",
    "LocalKnowledgeEngine",
    "LocalModelRegistry",
    "NaturalLanguageUnderstandingEngine",
    "OfflineAIOrchestrator",
    "OfflineCapabilityRegistry",
    "OfflineCapabilitySpec",
    "OfflineNLUResult",
    "OrderIntelligenceEngine",
    "ProductIntelligenceEngine",
    "ReasoningEngine",
    "RecommendationEngine",
    "ResourceManager",
    "SellerIntelligenceEngine",
    "SessionState",
    "ShopIntelligenceEngine",
    "SpeechIntelligenceEngine",
    "TranslationEngine",
    "WorkflowAutomationEngine",
    "levenshtein_distance",
    "offline_ai_orchestrator",
    "similarity_ratio",
]
