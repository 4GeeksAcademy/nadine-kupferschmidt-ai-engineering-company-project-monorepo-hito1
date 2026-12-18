import type {
  ExitReason,
  IngredientCategory,
  IngredientCountry,
  IngredientUnit,
  OrderType,
  WasteReason,
} from "@/types/inventory";

// Etiquetas visibles en español para las categorías de ingredientes.
export const CATEGORY_LABELS: Record<IngredientCategory, string> = {
  meat: "Carne",
  produce: "Verduras",
  sauce: "Salsas",
  beverage: "Bebidas",
  packaging: "Envases",
  cleaning: "Limpieza",
};

// Etiquetas visibles para los países.
export const COUNTRY_LABELS: Record<IngredientCountry, string> = {
  CO: "Colombia",
  US: "Estados Unidos",
};

// Etiquetas visibles para el motivo de una salida.
export const EXIT_REASON_LABELS: Record<ExitReason, string> = {
  consumption: "Consumo",
  waste: "Merma",
};

// Etiquetas visibles para la razón de una merma.
export const WASTE_REASON_LABELS: Record<WasteReason, string> = {
  expired: "Vencido",
  kitchen_error: "Error de cocina",
  theft_suspected: "Sospecha de robo",
};

// Etiquetas visibles para el tipo de orden.
export const ORDER_TYPE_LABELS: Record<OrderType, string> = {
  inbound: "Entrada",
  outbound: "Salida",
};

// Nombre de cada unidad en singular y plural.
export const UNIT_LABELS: Record<IngredientUnit, { singular: string; plural: string }> = {
  kg: { singular: "kg", plural: "kg" },
  litro: { singular: "litro", plural: "litros" },
  unidad: { singular: "unidad", plural: "unidades" },
};

// Formatea una cantidad con su unidad en español; usa singular solo si la cantidad es exactamente 1.
export function formatQuantity(quantity: number, unit: IngredientUnit): string {
  const formatted = quantity.toLocaleString("es", { maximumFractionDigits: 2 });
  const label = quantity === 1 ? UNIT_LABELS[unit].singular : UNIT_LABELS[unit].plural;
  return `${formatted} ${label}`;
}

// El briefing define los locales solo como números del 1 al 14; los nombres de las sedes se gestionan por separado.
export const LOCATION_IDS: number[] = Array.from({ length: 14 }, (_, index) => index + 1);

// Devuelve el nombre visible de un local.
export function formatLocation(id: number): string {
  return `Local ${id}`;
}

// Locales 1 a 10 son de Colombia y 11 a 14 de Estados Unidos (igual que LOCATIONS en seed_load.py).
export function getLocationCountry(locationId: number): "CO" | "US" {
  return locationId <= 10 ? "CO" : "US";
}

const CURRENCY_BY_COUNTRY: Record<"CO" | "US", "COP" | "USD"> = {
  CO: "COP",
  US: "USD",
};

// Moneda en la que se registra el costo de un local.
export function getLocationCurrency(locationId: number): "COP" | "USD" {
  return CURRENCY_BY_COUNTRY[getLocationCountry(locationId)];
}

// Nombre visible del local con su país, para los selects de local.
export function getLocationLabel(locationId: number): string {
  const countryName = getLocationCountry(locationId) === "CO" ? "Colombia" : "Estados Unidos";
  return `${formatLocation(locationId)} · ${countryName}`;
}

export type StockLevel = "low" | "warning" | "healthy";

// Umbrales de stock por unidad. Son distintos porque 10 kg de carne no equivalen a 10 cajas para llevar.
// Stock en "low" si es menor o igual a low; en "warning" si es menor o igual a warning; si no, "healthy".
export const STOCK_THRESHOLDS: Record<IngredientUnit, { low: number; warning: number }> = {
  kg: { low: 10, warning: 25 },
  litro: { low: 5, warning: 15 },
  unidad: { low: 50, warning: 150 },
};

// Indica el nivel de stock de un ingrediente según su unidad.
export function getStockLevel(stock: number, unit: IngredientUnit): StockLevel {
  const { low, warning } = STOCK_THRESHOLDS[unit];
  if (stock <= low) {
    return "low";
  }
  if (stock <= warning) {
    return "warning";
  }
  return "healthy";
}
