export const ROLES = {
  SUPER_ADMIN: { label: "Administrator", home: "/admin" },
  ACADEMIC_ADMIN: { label: "Academic administrator", home: "/academic" },
  LECTURER: { label: "Lecturer", home: "/lecturer" },
  STUDENT: { label: "Student", home: "/student" },
  AUDIT_REVIEWER: { label: "Privacy / audit reviewer", home: "/audit" },
};
export const ROLE_PRIORITY = ["SUPER_ADMIN", "ACADEMIC_ADMIN", "LECTURER", "STUDENT", "AUDIT_REVIEWER"];

export const roleCodes = (user) => [...new Set((user?.roles || []).map((r) => r.role))];
export const hasAnyRole = (user, allowed) => roleCodes(user).some((r) => allowed.includes(r));
export const primaryRole = (user) => ROLE_PRIORITY.find((r) => roleCodes(user).includes(r)) || null;
export const homePath = (user) => (primaryRole(user) ? ROLES[primaryRole(user)].home : "/unauthorized");
export const rolesWithHomes = (user) => ROLE_PRIORITY.filter((r) => roleCodes(user).includes(r)).map((r) => ({ code: r, ...ROLES[r] }));
