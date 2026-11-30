"""Compara costo y calidad: línea base contra la configuración optimizada.

Corre ``verification/eval_set.json`` contra el producto dos veces, con el modelo
simulado:

- **Línea base:** agente único, sin enrutamiento, sin ventana y sin caché.
- **Optimizada:** la configuración por omisión, con la caché de respuestas.

Cada caso se pregunta una vez con un historial de relleno, como una conversación
larga, y ``REPEATS`` veces sin historial, como preguntas sueltas que se repiten.
Pasa solo si la calidad no baja y el costo sí baja. Escribe
``output/cost-report.json`` e imprime una tabla Markdown.
"""

import json
import sys
from pathlib import Path

from verification.server import running_product

ROOT = Path(__file__).resolve().parent.parent
EVAL_SET = Path(__file__).resolve().parent / "eval_set.json"
REPORT = ROOT / "output" / "cost-report.json"
BASELINE = {
    "MULTI_AGENT": "false",
    "ROUTING": "false",
    "HISTORY_WINDOW": "1000",
    "ANSWER_CACHE_TTL_SECONDS": "0",
}
OPTIMIZED = {"ANSWER_CACHE_TTL_SECONDS": "300"}
REPEATS = 2
HISTORY = [
    {"role": role, "content": text}
    for _ in range(5)
    for role, text in (
        ("user", "Hola, necesito datos de un empleado del directorio de RH."),
        ("assistant", "Claro, dime el número de empleado o el departamento."),
    )
]


def is_correct(answer: str, case: dict) -> bool:
    """Indica si la respuesta cumple lo que pide el caso de evaluación."""
    if "must_include" in case:
        return all(text in answer for text in case["must_include"])
    return any(text.lower() in answer.lower() for text in case["any_of"])


def requests_for(cases: list[dict]) -> list[tuple[dict, list[dict]]]:
    """Las preguntas que se mandan: cada caso con historial y luego sin él.

    :return: Pares ``(caso, historial)``
    :rtype: list[tuple[dict, list[dict]]]
    """
    with_history = [(case, HISTORY) for case in cases]
    alone = [(case, []) for _ in range(REPEATS) for case in cases]
    return with_history + alone


def measure(client, cases: list[dict]) -> dict:
    """Pregunta cada caso y suma calidad, costo, tokens y aciertos de caché.

    :return: ``quality``, ``cost_usd``, ``input_tokens``, ``requests``,
        ``cache_hits`` y ``cost_per_request_usd``
    :rtype: dict
    """
    correct, cost, tokens, hits = 0, 0.0, 0, 0
    sent = requests_for(cases)
    for case, history in sent:
        body = client.post(
            "/ask", json={"question": case["question"], "history": history}
        ).json()
        correct += is_correct(body["answer"], case)
        cost += body["cost_usd"]
        tokens += body["input_tokens"]
        hits += body.get("supervisor_route") == "cache"
    return {
        "quality": correct / len(sent),
        "cost_usd": cost,
        "input_tokens": tokens,
        "requests": len(sent),
        "cache_hits": hits,
        "cost_per_request_usd": cost / len(sent),
    }


def verdict(baseline: dict, levers: dict) -> bool:
    """La regla de la sesión: misma calidad o mejor, y menos costo."""
    return levers["quality"] >= baseline["quality"] and (
        levers["cost_usd"] < baseline["cost_usd"]
    )


def report(baseline: dict, optimized: dict) -> dict:
    """Arma el reporte de costos con el ahorro y el veredicto.

    :param baseline: Resultado de :func:`measure` con la línea base
    :type baseline: dict
    :param optimized: Resultado de :func:`measure` con la configuración optimizada
    :type optimized: dict
    :return: Las dos mediciones, su configuración, ``savings_pct`` y ``passed``
    :rtype: dict
    """
    base_cost = baseline["cost_usd"]
    savings = (base_cost - optimized["cost_usd"]) / base_cost * 100 if base_cost else 0
    return {
        "baseline": {"env": BASELINE, **baseline},
        "optimized": {"env": OPTIMIZED, **optimized},
        "savings_pct": round(savings, 2),
        "passed": verdict(baseline, optimized),
    }


def markdown_table(result: dict) -> str:
    """La tabla Markdown del reporte, para la salida de la compuerta.

    :param result: Reporte de :func:`report`
    :type result: dict
    :return: La tabla y el ahorro
    :rtype: str
    """
    rows = [
        "| Configuración | Calidad | Costo USD | Costo por petición USD "
        "| Tokens de entrada | Aciertos de caché |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name in ("baseline", "optimized"):
        item = result[name]
        rows.append(
            f"| {name} | {item['quality']:.0%} | {item['cost_usd']:.6f} "
            f"| {item['cost_per_request_usd']:.8f} | {item['input_tokens']} "
            f"| {item['cache_hits']} |"
        )
    rows.append("")
    rows.append(f"Ahorro: {result['savings_pct']} %")
    return "\n".join(rows)


def main() -> int:
    """Mide las dos configuraciones, escribe el reporte y decide."""
    cases = json.loads(EVAL_SET.read_text(encoding="utf-8"))
    with running_product(8767, **BASELINE) as client:
        baseline = measure(client, cases)
    with running_product(8768, **OPTIMIZED) as client:
        optimized = measure(client, cases)
    result = report(baseline, optimized)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(markdown_table(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
