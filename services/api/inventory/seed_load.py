import math
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from itertools import cycle

from sqlmodel import Session, select

from auth.database import users
from inventory.database import create_db_and_tables, engine
from inventory.models import Ingredient, IngredientEntry, IngredientExit


SEED = 42
SKU_PREFIX = "LOAD-"
ENTRY_COUNT = 20_000
EXIT_COUNT = 15_000
BATCH_SIZE = 1000
# Tope de salidas por ingrediente: 80 % de sus entradas, para que el stock nunca sea negativo
EXIT_SHARE = 0.8
CONSUMPTION_SHARE = 0.9
REFERENCE_DATE = datetime(2026, 12, 1, tzinfo=timezone.utc)
DAYS = 365

LOCATIONS = {"CO": list(range(1, 11)), "US": list(range(11, 15))}
QUANTITY_RANGE = {"kg": (5, 60), "litro": (5, 40)}

SUPPLIERS = [
    "Carnes del Valle S.A.",
    "Frigorífico Antioqueño",
    "Distribuidora Mercar",
    "Verduras La Huerta",
    "Bebidas del Norte Ltda.",
    "Salsas Artesanales Ltda.",
    "Empaques Andinos",
    "Aseo Industrial del Caribe",
    "MiamiMeat Co.",
    "Fresh Produce Florida",
    "Beverage Hub LLC",
    "Packaging Pro USA",
]

MEAT = [
    "Falda de ternera", "Costilla de cerdo", "Costilla de res", "Pechuga de pollo", "Muslo de pollo",
    "Alas de pollo", "Pierna de cordero", "Lomo de cerdo", "Chuleta de cerdo", "Bondiola de cerdo",
    "Entraña", "Churrasco", "Punta de anca", "Costilla baby back", "Picanha",
    "Lomo de res", "Solomillo", "Mollejas de res", "Chorizo artesanal", "Morcilla",
    "Salchicha ahumada", "Longaniza", "Tocino ahumado", "Panceta de cerdo", "Carne molida de res",
    "Carne molida de cerdo", "Pollo entero", "Pato entero", "Codorniz", "Pavo en trozos",
    "Pulpo cocido", "Camarón pelado", "Pescado tilapia", "Salmón fileteado", "Costilla de cordero",
    "Cola de res", "Ojo de bife", "Hígado de res", "Costilla de cerdo ahumada", "Pechuga de pavo",
]

PRODUCE = [
    "Yuca", "Papa criolla", "Papa pastusa", "Plátano maduro", "Plátano verde",
    "Cebolla cabezona", "Cebolla larga", "Tomate chonto", "Tomate cherry", "Ajo",
    "Ají dulce", "Aguacate hass", "Limón Tahití", "Pimentón rojo", "Pimentón verde",
    "Zanahoria", "Repollo blanco", "Lechuga crespa", "Espinaca", "Cilantro",
    "Perejil", "Champiñón", "Maíz tierno", "Calabacín", "Berenjena",
    "Pepino cohombro", "Apio", "Brócoli", "Coliflor", "Remolacha",
    "Jengibre", "Cebolla morada", "Mango", "Piña", "Naranja",
    "Maracuyá", "Fríjol verde", "Arveja verde", "Aguacate papelillo", "Hierbabuena",
]

SAUCE = [
    "Chimichurri", "Salsa BBQ de la casa", "Salsa criolla", "Salsa de ají picante", "Salsa chimichurri picante",
    "Salsa de mostaza dulce", "Salsa de ajo", "Mayonesa", "Salsa rosada", "Salsa tártara",
    "Salsa de tomate", "Salsa Worcestershire", "Salsa de soya", "Salsa teriyaki", "Aceite de oliva",
    "Aceite vegetal", "Vinagre balsámico", "Vinagre de manzana", "Miel de abejas", "Salsa de maracuyá",
    "Salsa de guayaba", "Salsa de piña", "Marinada cítrica", "Marinada de ajo y romero", "Salsa picante Tabasco",
    "Sriracha", "Salsa de queso cheddar", "Salsa de chipotle", "Mojo de ajo", "Salsa de cilantro",
    "Pesto de albahaca", "Salsa agridulce", "Ketchup", "Mostaza amarilla", "Salsa de habanero",
]

BEVERAGE = [
    "Gaseosa de cola", "Gaseosa de naranja", "Gaseosa de limón", "Agua mineral con gas", "Agua sin gas",
    "Jugo de naranja natural", "Limonada de panela", "Té helado de durazno", "Té helado de limón", "Cerveza Pilsen",
    "Cerveza artesanal IPA", "Cerveza rubia", "Vino tinto de la casa", "Vino blanco de la casa", "Aguardiente",
    "Ron añejo", "Jugo de mango", "Jugo de maracuyá", "Café frío concentrado", "Leche entera",
    "Leche deslactosada", "Crema de leche", "Agua de panela", "Limonada natural", "Smoothie de fresa",
    "Bebida energética", "Tónica", "Gaseosa de uva", "Jugo de piña", "Sidra de manzana",
    "Soda italiana", "Agua de coco", "Refresco de tamarindo", "Batido de chocolate", "Ginger ale",
]

PACKAGING = [
    "Caja para llevar (M)", "Caja para llevar (G)", "Caja para llevar (P)", "Vaso desechable 16 oz", "Vaso desechable 12 oz",
    "Tapa para vaso", "Pitillo de papel", "Pitillo plástico", "Bolsa kraft mediana", "Bolsa kraft grande",
    "Servilleta de papel", "Plato desechable", "Cubierto de madera", "Tenedor plástico", "Cuchillo plástico",
    "Cuchara plástico", "Bandeja de cartón", "Envase de aluminio", "Tapa para envase", "Etiqueta adhesiva",
    "Papel parafinado", "Contenedor térmico", "Bolsa de papel con asa", "Caja de cartón para pizza", "Sticker de marca",
]

CLEANING_LIQUIDS = [
    "Desengrasante industrial", "Detergente para lavavajillas", "Desinfectante multiusos", "Cloro para piso",
    "Jabón líquido de manos", "Limpiavidrios", "Removedor de sarro", "Blanqueador", "Limpiador de parrilla",
    "Ambientador", "Alcohol antiséptico", "Gel antibacterial",
]

CLEANING_SUPPLIES = [
    "Esponja de fibra", "Guantes de nitrilo", "Trapo de microfibra", "Escoba", "Recogedor",
    "Bolsa de basura 50 L", "Bolsa de basura 80 L", "Rollo de papel higiénico", "Toalla de papel", "Delantal desechable",
    "Gorro de cocina desechable", "Cepillo para parrilla", "Raspador de parrilla",
]

# (categoría, unidad, nombres, cantidad de ingredientes)
GROUPS = [
    ("meat", "kg", MEAT, 40),
    ("produce", "kg", PRODUCE, 40),
    ("sauce", "litro", SAUCE, 35),
    ("beverage", "litro", BEVERAGE, 35),
    ("packaging", "unidad", PACKAGING, 25),
    ("cleaning", "litro", CLEANING_LIQUIDS, 12),
    ("cleaning", "unidad", CLEANING_SUPPLIES, 13),
]


def build_ingredient_specs() -> list[dict]:
    specs = []
    sku_counter: dict[str, int] = defaultdict(int)
    for category, unit, names, quota in GROUPS:
        assert len(names) >= quota, f"Faltan nombres para la categoría {category}"
        for name in names[:quota]:
            sku_counter[category] += 1
            index = len(specs)
            specs.append({
                "name": name,
                "sku": f"{SKU_PREFIX}{category.upper()}-{sku_counter[category]:03d}",
                "unit": unit,
                "category": category,
                # Alterna CO y US para que queden mezclados
                "country": "CO" if index % 2 == 0 else "US",
            })
    return specs


def random_created_at() -> datetime:
    return REFERENCE_DATE - timedelta(seconds=random.randrange(DAYS * 24 * 3600))


def random_quantity(unit: str) -> float:
    if unit == "unidad":
        return float(random.randint(50, 500))
    low, high = QUANTITY_RANGE[unit]
    return round(random.uniform(low, high), 2)


def save_in_batches(records: list, label: str) -> None:
    total = len(records)
    for start in range(0, total, BATCH_SIZE):
        batch = records[start:start + BATCH_SIZE]
        with Session(engine) as session:
            session.add_all(batch)
            session.commit()
        print(f"  {label}: {min(start + BATCH_SIZE, total)}/{total}")


def main() -> None:
    """Carga 200 ingredientes, 20.000 entradas y 15.000 salidas de prueba para medir rendimiento."""
    create_db_and_tables()

    with Session(engine) as session:
        if session.exec(select(Ingredient).where(Ingredient.sku.startswith(SKU_PREFIX))).first() is not None:
            print(f"Ya existen ingredientes con SKU que empieza con '{SKU_PREFIX}'; no se cargó nada.")
            return

    registered = users.all()
    if not registered:
        print("No hay usuarios registrados. Registra uno primero y vuelve a ejecutar el seed.")
        return
    user_uuids = cycle([user["id"] for user in registered[:2]])

    random.seed(SEED)

    specs = build_ingredient_specs()
    spec_count = len(specs)

    entry_specs = []
    entry_totals: dict[int, float] = defaultdict(float)
    for _ in range(ENTRY_COUNT):
        index = random.randrange(spec_count)
        spec = specs[index]
        quantity = random_quantity(spec["unit"])
        entry_totals[index] += quantity
        entry_specs.append({
            "index": index,
            "quantity": quantity,
            "supplier_name": random.choice(SUPPLIERS),
            "location_id": random.choice(LOCATIONS[spec["country"]]),
            "created_at": random_created_at(),
            "user_uuid": next(user_uuids),
        })

    eligible = [index for index in range(spec_count) if entry_totals[index] > 0]
    exit_picks = [random.choice(eligible) for _ in range(EXIT_COUNT)]
    exit_weights = [random.uniform(0.5, 1.5) for _ in range(EXIT_COUNT)]
    weight_sum: dict[int, float] = defaultdict(float)
    for index, weight in zip(exit_picks, exit_weights):
        weight_sum[index] += weight

    exit_specs = []
    exit_totals: dict[int, float] = defaultdict(float)
    for index, weight in zip(exit_picks, exit_weights):
        # Reparte el tope de cada ingrediente según el peso; redondear hacia abajo evita pasarse del tope
        quantity = math.floor(entry_totals[index] * EXIT_SHARE * weight / weight_sum[index] * 100) / 100
        exit_totals[index] += quantity
        exit_specs.append({
            "index": index,
            "quantity": quantity,
            "reason": "consumption" if random.random() < CONSUMPTION_SHARE else "waste",
            "location_id": random.choice(LOCATIONS[specs[index]["country"]]),
            "created_at": random_created_at(),
            "user_uuid": next(user_uuids),
        })

    for index, total_out in exit_totals.items():
        assert total_out < entry_totals[index], f"Stock negativo en {specs[index]['sku']}"

    print(f"Generados: {spec_count} ingredientes, {len(entry_specs)} entradas, {len(exit_specs)} salidas.")
    print("Insertando ingredientes:")
    save_in_batches([Ingredient(**spec) for spec in specs], "ingredientes")

    with Session(engine) as session:
        ids_by_sku = {
            ingredient.sku: ingredient.id
            for ingredient in session.exec(select(Ingredient).where(Ingredient.sku.startswith(SKU_PREFIX))).all()
        }
    ids = [ids_by_sku[spec["sku"]] for spec in specs]

    print("Insertando entradas:")
    entries = [
        IngredientEntry(
            ingredient_id=ids[spec["index"]],
            quantity=spec["quantity"],
            supplier_name=spec["supplier_name"],
            location_id=spec["location_id"],
            created_at=spec["created_at"],
            user_uuid=spec["user_uuid"],
        )
        for spec in entry_specs
    ]
    save_in_batches(entries, "entradas")

    print("Insertando salidas:")
    exits = [
        IngredientExit(
            ingredient_id=ids[spec["index"]],
            quantity=spec["quantity"],
            reason=spec["reason"],
            location_id=spec["location_id"],
            created_at=spec["created_at"],
            user_uuid=spec["user_uuid"],
        )
        for spec in exit_specs
    ]
    save_in_batches(exits, "salidas")

    print("Registros creados:")
    print(f"  ingredient: {len(specs)}")
    print(f"  ingrediententry: {len(entries)}")
    print(f"  ingredientexit: {len(exits)}")


if __name__ == "__main__":
    main()
