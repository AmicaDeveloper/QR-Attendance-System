/** Date-input values (YYYY-MM-DD) → ISO instants covering the whole local day. */
export const dayStartIso = (d) => (d ? new Date(`${d}T00:00:00`).toISOString() : undefined);
export const dayEndIso = (d) => (d ? new Date(`${d}T23:59:59.999`).toISOString() : undefined);
