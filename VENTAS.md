# Vender la auditoría

Dos piezas listas para enviar. Nada aquí promete ingresos: se vende **capacidad
medida**, y el archivo es el mismo que produce el instrumento.

## Guion de WhatsApp / LinkedIn (716 caracteres)

```
Hola [nombre], soy [yo] de Studio City.

Te mando una auditoría de tu agenda en un solo archivo HTML, gratis y sin acceso a tu sistema. Sólo necesito dos cosas que ya tienes: la lista de servicios con duración y precio, y los huecos libres de una semana (o las citas con tu horario de apertura).

Qué te devuelve, en minutos y en pesos:

· cuánto de tu jornada no se puede vender con el menú que tienes hoy, y por qué — aritmética, no opinión;
· cuánto recuperas sólo reacomodando citas ya vendidas, sin subir una sola tarifa;
· qué duración te falta en el menú y cuánto sumaría.

No estima demanda ni promete ingresos: mide capacidad. Si el número te sirve, hablamos de Studio City. Si no, el archivo es tuyo igual.
```

Sustituye `[nombre]` y `[yo]`. El gancho es el archivo, no la llamada: la
auditoría va adjunta en el primer mensaje y no pide reunión previa. Si el dueño
manda su hoja, la auditoría de verdad toma minutos, no una demo.

## Ficha técnica (1198 caracteres)

```
discrete-capacity-auditor — auditoría de capacidad de agenda

Qué es. Convierte la hoja de servicios y la agenda de un negocio con cita en un informe HTML estático: un archivo, sin script, sin red. Mismos insumos, mismos bytes.

Qué mide, con aritmética entera exacta.
· Minutos no vendibles: el tiempo libre que ningún servicio del menú puede llenar.
· Recuperación por compactación: cuánto se recupera resecuenciando citas ya vendidas sin tocar tarifas, medido dentro de cada jornada — un hueco del lunes no absorbe uno del martes.
· Recuperación por menú: qué duración añadida captura más minutos muertos y cuánto sumaría a la tarifa declarada.
· Ingreso techo: el máximo si todo minuto libre se vendiera al mejor mix. Techo, no caja.

Qué no mide. Demanda, ausencias, overbooking, tarifa dinámica ni clientes que nunca reservaron. Duración sin precio: NO_COTIZADO; duración que el menú no vende: FUERA DEL MENÚ. Ninguna tarifa se inventa.

Insumos. CSV o JSON: duracion_min/precio; huecos (gap_min) o citas (inicio/fin) con apertura y cierre. Cero dependencias externas.

Ejecución. uvx --from git+https://github.com/alexisromtz-lab/discrete-capacity-auditor discrete-capacity --self-test

MIT.
```

## Qué decir cuando preguntan por el dinero

* **Compactación** es la única palanca que no exige cambiar precios ni convencer a
  nadie: reacomodar citas ya vendidas. Es una **cota** — supone que toda cita se
  puede mover. Si el dueño dice que no puede mover citas, la palanca baja a cero y
  se dice.
* **Rellenar** exige una decisión de menú y una tarifa. Sin tarifa declarada el
  informe publica `FUERA DEL MENÚ`, y el precio lo pone el dueño, no el informe.
* **Nunca** convertir el techo de ingreso en promesa. El informe ya separa techo de
  caja; repetirlo mal en el chat quema la única credibilidad que da el instrumento.

## Cierre

La puerta de entrada es la auditoría gratuita. La conversión es la agenda que
deja de perder minutos sola: `Studio City` cobra por la suscripción que mantiene
esa agenda llena, no por el diagnóstico.
