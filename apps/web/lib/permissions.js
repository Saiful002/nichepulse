export const PERMISSIONS = {
  ORGANIZATION_READ: "organization.read",
  ORGANIZATION_UPDATE: "organization.update",
  ORGANIZATION_TRANSFER_OWNERSHIP: "organization.transfer_ownership",
  MEMBERS_READ: "members.read",
  MEMBERS_INVITE: "members.invite",
  MEMBERS_UPDATE_ROLE: "members.update_role",
  MEMBERS_REMOVE: "members.remove",
  INVITATIONS_REVOKE: "invitations.revoke",
  BUSINESS_PROFILE_READ: "business_profile.read",
  BUSINESS_PROFILE_UPDATE: "business_profile.update",
  ORGANIZATION_BRANDS_READ: "organization_brands.read",
  ORGANIZATION_BRANDS_MANAGE: "organization_brands.manage",
  MARKETS_READ: "markets.read",
  MARKETS_MANAGE: "markets.manage",
  COMPETITORS_READ: "competitors.read",
  COMPETITORS_CREATE: "competitors.create",
  COMPETITORS_UPDATE: "competitors.update",
  COMPETITORS_ARCHIVE: "competitors.archive",
  SOURCES_READ: "sources.read",
  SOURCES_CONFIGURE: "sources.configure",
  SOURCES_REQUEST: "sources.request",
  MONITORING_READ: "monitoring.read",
  MONITORING_UPDATE: "monitoring.update",
  ONBOARDING_READ: "onboarding.read",
  ONBOARDING_MANAGE: "onboarding.manage",
  INTELLIGENCE_READ: "intelligence.read",
  INTELLIGENCE_REVIEW: "intelligence.review",
  REPORTS_READ: "reports.read",
  REPORTS_MANAGE: "reports.manage",
  BILLING_READ: "billing.read",
  BILLING_MANAGE: "billing.manage",
};

export function hasPermission(organizationOrMembership, permission) {
  if (!organizationOrMembership || !Array.isArray(organizationOrMembership.permissions)) {
    return false;
  }
  return organizationOrMembership.permissions.includes(permission);
}
