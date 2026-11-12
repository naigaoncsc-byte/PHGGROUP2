// Imperative, centralized delete confirmation. The host dialog is mounted once in AdminLayout.
let handler = null;
export const registerDeleteConfirm = (fn) => { handler = fn; return () => { if (handler === fn) handler = null; }; };
/** confirmDelete("Leads", "Delete lead Rahul?") → Promise<boolean>. Falls back to window.confirm if no host is mounted. */
export const confirmDelete = (module, message) => (handler ? handler({ module, message }) : Promise.resolve(window.confirm(message)));
export const canDelete = (user) => ["super_admin", "admin"].includes(user?.role);
