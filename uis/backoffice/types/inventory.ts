// Valores permitidos por la API de inventario.
export type IngredientUnit = "kg" | "litro" | "unidad";
export type IngredientCategory =
  | "meat"
  | "produce"
  | "sauce"
  | "beverage"
  | "packaging"
  | "cleaning";
export type IngredientCountry = "CO" | "US";
export type ExitReason = "consumption" | "waste";
export type WasteReason = "expired" | "kitchen_error" | "theft_suspected";
export type OrderType = "inbound" | "outbound";

// Ingrediente con el stock calculado (entradas menos salidas).
export type Ingredient = {
  id: number;
  name: string;
  sku: string;
  unit: IngredientUnit;
  category: IngredientCategory;
  country: IngredientCountry;
  current_stock: number;
};

// Datos para registrar una entrega de proveedor.
export type IngredientEntryCreate = {
  ingredient_id: number;
  quantity: number;
  supplier_name: string;
  location_id: number;
  unit_cost: number;
};

// Entrega de proveedor devuelta por la API. Las fechas llegan como texto.
export type IngredientEntry = {
  id: number;
  ingredient_id: number;
  quantity: number;
  supplier_name: string;
  location_id: number;
  created_at: string;
  user_uuid: string;
  unit_cost: number | null;
  // Calculados por la API contra las entradas anteriores del mismo ingrediente, proveedor y país.
  reference_unit_cost: number | null;
  variance_pct: number | null;
  price_variance_detected: boolean;
};

// Datos para registrar un consumo o merma. waste_reason solo se envía con reason "waste".
export type IngredientExitCreate = {
  ingredient_id: number;
  quantity: number;
  reason: ExitReason;
  location_id: number;
  waste_reason?: WasteReason;
};

// Salida de ingrediente devuelta por la API. Las fechas llegan como texto.
export type IngredientExit = {
  id: number;
  ingredient_id: number;
  quantity: number;
  reason: ExitReason;
  location_id: number;
  created_at: string;
  user_uuid: string;
  waste_reason: WasteReason | null;
  // Stock del ingrediente en el local después de la salida y su mínimo.
  stock_after: number;
  min_threshold: number;
  threshold_triggered: boolean;
};

// Entrada o salida que devuelve GET /inventory/orders.
export type InventoryOrder = {
  id: number;
  order_type: OrderType;
  ingredient_id: number;
  ingredient_name: string;
  ingredient_sku: string;
  unit: IngredientUnit;
  quantity: number;
  location_id: number;
  supplier_name: string | null;
  reason: ExitReason | null;
  unit_cost: number | null;
  waste_reason: WasteReason | null;
  user_uuid: string;
  created_at: string;
};
