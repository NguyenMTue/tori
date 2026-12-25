/** The order number people read out: the first 8 characters of its id. */
export const orderCode = (id: string) => id.slice(0, 8).toUpperCase();
