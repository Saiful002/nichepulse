"""SQLAlchemy ORM models registration."""

from app.models.audit_log import AuditLog
from app.models.billing import (
    BillingCustomer,
    CheckoutSession,
    EntitlementOverride,
    Invoice,
    Payment,
    Plan,
    PlanPrice,
    PlanVersion,
    Subscription,
    SubscriptionHistory,
    UsageCounter,
    UsageEvent,
    UsageReservation,
    WebhookEvent,
)
from app.models.brand import Brand, BrandAlias, BrandDomain, BrandIndustry
from app.models.business_profile import BusinessProfile, OrganizationBrand, OrganizationMarket
from app.models.competitor import Competitor
from app.models.competitor_discovery import (
    AIUsageLog,
    BusinessWebsiteAnalysis,
    CompetitorDiscoveryCandidate,
    CompetitorDiscoveryEvidence,
    CompetitorDiscoveryJob,
)
from app.models.data_collection import (
    ChangeIntelligenceRecord,
    CollectionJob,
    DetectedChange,
    NormalizedProduct,
    PriceSnapshot,
    ProductSnapshot,
    ProductVariant,
    RawObservation,
)
from app.models.data_source import (
    DataSource,
    OnboardingProgress,
    ReviewRequest,
    SourcePolicy,
    SourceSubscription,
)
from app.models.industry import Industry
from app.models.intelligence import (
    InsightEvidence,
    IntelligenceInsight,
    IntelligenceRun,
    MarketTrend,
    ProductOpportunity,
    SentimentAnalysis,
    StrategicRecommendation,
)
from app.models.invitation import OrganizationInvitation
from app.models.membership import OrganizationMember
from app.models.monitoring import (
    CompetitorMonitoringOverride,
    IntelligenceCategory,
    MonitoringPreference,
)
from app.models.oauth_account import OAuthAccount
from app.models.organization import Organization
from app.models.password_reset_token import PasswordResetToken
from app.models.reporting import (
    Report,
    ReportDelivery,
    ReportGenerationJob,
    ReportRecipient,
    ReportSchedule,
    ReportTemplate,
)
from app.models.session import AuthSession
from app.models.user import User
from app.models.verification_token import EmailVerificationToken

__all__ = [
    "AIUsageLog",
    "AuditLog",
    "AuthSession",
    "BillingCustomer",
    "Brand",
    "BrandAlias",
    "BrandDomain",
    "BrandIndustry",
    "BusinessProfile",
    "BusinessWebsiteAnalysis",
    "ChangeIntelligenceRecord",
    "CheckoutSession",
    "CollectionJob",
    "Competitor",
    "CompetitorDiscoveryCandidate",
    "CompetitorDiscoveryEvidence",
    "CompetitorDiscoveryJob",
    "CompetitorMonitoringOverride",
    "DataSource",
    "DetectedChange",
    "EmailVerificationToken",
    "EntitlementOverride",
    "Industry",
    "InsightEvidence",
    "IntelligenceCategory",
    "IntelligenceInsight",
    "IntelligenceRun",
    "Invoice",
    "MarketTrend",
    "MonitoringPreference",
    "NormalizedProduct",
    "OAuthAccount",
    "OnboardingProgress",
    "Organization",
    "OrganizationBrand",
    "OrganizationInvitation",
    "OrganizationMember",
    "OrganizationMarket",
    "PasswordResetToken",
    "Payment",
    "Plan",
    "PlanPrice",
    "PlanVersion",
    "PriceSnapshot",
    "ProductOpportunity",
    "ProductSnapshot",
    "ProductVariant",
    "RawObservation",
    "Report",
    "ReportDelivery",
    "ReportGenerationJob",
    "ReportRecipient",
    "ReportSchedule",
    "ReportTemplate",
    "ReviewRequest",
    "SentimentAnalysis",
    "SourcePolicy",
    "SourceSubscription",
    "StrategicRecommendation",
    "Subscription",
    "SubscriptionHistory",
    "UsageCounter",
    "UsageEvent",
    "UsageReservation",
    "User",
    "WebhookEvent",
]
