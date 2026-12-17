/** Privilege tulis NexusCore: LDAP user.description harus tepat "IT". */
export function isIT(user) {
  return Boolean(user && user.description === "IT");
}
