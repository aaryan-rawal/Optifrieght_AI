import type { UserRole } from "../api/types";

const ROLE_LABELS: Record<UserRole, string> = {
  client: "Client",
  cargo_owner: "Company",
  organization_owner: "Company",
  organization_admin: "Company Admin",
  organization_manager: "Company Admin",
  organization_staff: "Company Admin",
  driver: "Driver",
  platform_owner: "Owner",
  platform_admin: "Owner",
  admin: "Owner",
};

export function roleLabel(role: UserRole): string {
  return ROLE_LABELS[role];
}
