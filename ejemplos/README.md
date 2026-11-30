# Ejemplos: tres auditorías completas

Cada carpeta trae la hoja que un negocio exporta (`menu.csv`, `agenda.csv`) y la
auditoría que el instrumento produce con esa hoja (`audit.html`). El HTML se
regenera **byte a byte**: `tests/test_ejemplos.py` falla si el archivo publicado
deja de ser la salida del código que se envía.

Las tres agendas son sintéticas y están declaradas como tales: no son datos de
ningún cliente. Lo que sí es real es la aritmética — mismos insumos, mismos bytes.

## Cómo regenerar

```
python -m discrete_capacity report --menu ejemplos/padel/menu.csv \
    --agenda ejemplos/padel/agenda.csv --open 08:00 --close 22:00 \
    --candidates 30,45 --services 30:300,45:380 --out ejemplos/padel/audit.html

python -m discrete_capacity report --menu ejemplos/barberia/menu.csv \
    --agenda ejemplos/barberia/agenda.csv --open 10:00 --close 20:00 \
    --candidates 15,90 --services 15:150,90:600 --out ejemplos/barberia/audit.html

python -m discrete_capacity report --menu ejemplos/spa/menu.csv \
    --agenda ejemplos/spa/agenda.csv --open 08:00 --close 20:00 \
    --candidates 30,120 --services 30:300,120:1200 --out ejemplos/spa/audit.html
```

`--services` se mezcla sobre la hoja tarifa por tarifa y puede cotizar una
duración que el menú todavía no vende: así un candidato lleva precio hipotético
sin entrar al catálogo. La ventana (`--open`/`--close`) es la del negocio, no la
del día completo: declararla más ancha de lo que abre inventa minutos muertos.

## Qué mide cada caso

Una sola unidad de capacidad por vertical — una cancha, una silla, una cabina —
para que el número no presuma recursos que la hoja no declara. Un club con cuatro
canchas multiplica por cuatro, y eso lo dice el dueño, no el informe.

| vertical | jornadas | min libres | recuperable compactando | MXN/semana compactando |
|---|---|---|---|---|
| pádel, 1 cancha | 5 | 2700 | 120 min | 950 |
| barbería, 1 silla | 6 | 2220 | 150 min | 1 350 |
| spa/pilates, 1 cabina | 5 | 2080 | 420 min | 5 950 |

La columna de dinero es un **techo**: sale sólo de las tarifas que la hoja cotiza y
supone que los minutos muertos, ya contiguos, se venden. Es el valor de lo que hoy
no cabe en ningún servicio, no la caja de la semana. La sesión de
90 min del spa está deliberadamente sin precio: el informe publica que queda
fuera del ingreso en vez de imputarle un promedio.

## Los dos candados que estas muestras demuestran

* **Compactación por jornada.** La cota se mide dentro de cada día y se suma; un
  hueco del lunes no absorbe uno del martes. Con un solo día coincide con la cota
  global, y por eso el error es invisible hasta que hay dos.
* **Ninguna tarifa inventada.** Duración sin precio en la hoja ⇒ `NO_COTIZADO`;
  duración que el menú no vende ⇒ `FUERA DEL MENÚ`. Ni un cero, ni un promedio,
  ni un vecino.
