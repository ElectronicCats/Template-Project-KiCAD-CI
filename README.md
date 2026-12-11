
# Plantilla para proyectos de ingeniería

Esta plantilla es la base para cualquier proyecto desarrollado en Electronic Cats.

Automáticamente, se generarán todos los archivos necesarios para la compra de material, fabricación y ensamble.

Así como documentos complementarios para un proyecto completo.

  

> Este README.md puede ser utilizado como plantilla para documentación, de esta manera se puede incluir generalidades, recomendaciones y todo lo necesario para entender el proyecto.

  

## ¿Cómo utilizar esta plantilla?

Para comenzar un nuevo proyecto, presiona el botón de "Use this template".

  

### KiCad

Para esta plantilla, el hardware debe de ser diseñado y/o desarrollado en KiCad 9.

Al término del diseño del proyecto, KiCad deberá de generar los siguientes archivos:

  

- nombre_del_proyecto.kicad_pro

- nombre_de_la_pcb.kicad_pcb

- nombre_del_esquematico.kicad_sch

  

Además de archivos temporales, los cuales Git ignora al momento de cualquier push.

[Archivos ignorados](.gitignore)

  

Estos archivos deberán ser guardados dentro de la carpeta de [hardware](hardware/).

  

### Campos de la plantilla (KiBot y Odoo)

Cada símbolo que se monta lleva estos campos. KiBot los pone en la BOM en CSV (`hardware/electroniccats_sch.kibot.yaml`) y el plugin OdooPLM los lee para cotizar y subir la lista a Odoo.

| Campo | Qué lleva |
|---|---|
| `LCSC#` | Número de LCSC de la pieza que monta JLCPCB, por ejemplo `C25804`. |
| `Proveedor` | Proveedor de esa pieza, normalmente `LCSC`. |
| `manf#` | Número de parte del fabricante de la pieza de LCSC. |
| `manf#_alt` | Número de parte de la pieza que se compra al distribuidor cuando se monta en casa, si es otra. |
| `Proveedor_alt` | Distribuidor de esa pieza: `Mouser` o `DigiKey`. |

Usa los nombres tal cual, con `#` y guion bajo. El plugin también acepta `LCSC` y `#LCSC`, pero KiBot solo lee `LCSC#`.

Si una pieza trae `LCSC#`, su `Proveedor` es `LCSC` (o `JLCPCB`, que monta piezas de LCSC). Un distribuidor como Mouser o DigiKey nunca va en `Proveedor`: va en `Proveedor_alt`, con su número de parte en `manf#_alt`.

Los símbolos que no se compran, como `Connector:TestPoint` o un contacto que es solo cobre del PCB (por ejemplo, una tarjeta ISO7816 hecha con la misma placa), no llevan número de parte. En KiCad márcalos con «Excluir de la lista de materiales» en sus propiedades, para que no salgan en la BOM ni en la revisión.

#### Proyecto nuevo desde la plantilla de KiCad

La carpeta [`kicad-template/ElectronicCats`](kicad-template/ElectronicCats) es una plantilla de proyecto de KiCad. Ya trae los campos de arriba como plantillas de campo (Configuración del esquemático, Plantillas de nombres de campo) y dos variables de texto:

- `EC_TEMPLATE_VERSION`: versión de esta plantilla. No la cambies.
- `EC_PROJECT_TYPE`: `catalogo` para un producto de catálogo, o `empresa` para un proyecto para empresa, que nunca va a la tienda web.

Para usarla, copia la carpeta `ElectronicCats` a tu carpeta de plantillas de KiCad (la ruta está en Preferencias, Configurar rutas, `KICAD_USER_TEMPLATE_DIR`) y crea el proyecto con Archivo, Nuevo proyecto desde plantilla. Guarda el proyecto dentro de `hardware/`.

#### Revisar un repo contra la plantilla

El script [`scripts/check_kicad_template.py`](scripts/check_kicad_template.py) revisa un repo de hardware antes de usarlo con el plugin OdooPLM y Odoo. Solo necesita Python 3.9 o más nuevo, sin instalar nada, y corre igual en Linux, Windows y macOS.

```bash
python scripts/check_kicad_template.py <ruta_del_repo>
python scripts/check_kicad_template.py <ruta_del_repo> --fix --project-type empresa
python scripts/check_kicad_template.py <ruta_del_repo> --json
```

Revisa tres cosas, cada una por archivo:

- **KiBot**: que `hardware/electroniccats_sch.kibot.yaml` exista y que la salida `bom_csv` tenga una columna para cada uno de los cinco campos, con el nombre exacto.
- **Proyectos** (`hardware/**/*.kicad_pro`): que tengan los cinco campos en las plantillas de campo, que `EC_TEMPLATE_VERSION` sea la de esta plantilla (falta o es más vieja: error) y que `EC_PROJECT_TYPE` sea `catalogo` o `empresa`. Si está vacío, el ingeniero debe elegir.
- **Esquemáticos** del proyecto, incluidas sus hojas: cada símbolo que se monta debe tener `LCSC#` o `manf#` con valor (error si no; si el símbolo no se compra, se marca «Excluir de la lista de materiales»). Se avisa:
  - si usa un nombre alterno como `MPN` o `LCSC`;
  - si trae `manf#_alt` sin `Proveedor_alt` o al revés;
  - si trae `LCSC#` sin `Proveedor` (un solo aviso por esquemático, con la lista de referencias);
  - si trae `LCSC#` con un `Proveedor` que no es `LCSC` ni `JLCPCB` (un aviso por símbolo: el distribuidor va en `Proveedor_alt`).

  Se omiten los símbolos de alimentación, los `#`, los DNP y los que no van en la BOM.

Con `--fix` el script solo arregla lo estructural:

- agrega o corrige las columnas de `bom_csv` en el yaml de KiBot, sin tocar el resto del archivo;
- agrega a cada `.kicad_pro` los campos que falten y pone `EC_TEMPLATE_VERSION`;
- pone `EC_PROJECT_TYPE` solo si pasas `--project-type` y el valor actual no es válido (nunca pisa una elección ya hecha).

Nunca modifica los esquemáticos ni los datos de los componentes: los números de parte faltantes y los nombres alternos de campo solo se reportan, y se corrigen en KiCad o con el plugin. Al terminar imprime qué cambió, y se puede correr otra vez sin que cambie nada más.

Código de salida: `0` si no hay errores (los avisos no cuentan), `1` si hay al menos un error y `2` si la ruta no existe. Con `--json` imprime una lista con `file`, `severity` y `message`.

### Configuración de automatización

Los workflows de GitHub Actions detectan automáticamente los archivos de KiCAD en el directorio `hardware/`. No es necesario modificar ningún archivo de configuración.

Los workflows buscarán automáticamente:
- El primer archivo `.kicad_pcb` encontrado en `hardware/`
- El archivo `.kicad_sch` que coincida con el nombre del PCB
- Si no hay coincidencia exacta, usará el primer `.kicad_sch` disponible

**Nota**: Asegúrate de que los archivos de KiCAD estén guardados en la carpeta `hardware/` con sus extensiones correctas (`.kicad_pro`, `.kicad_pcb`, `.kicad_sch`).

**Repos con varias placas:** por ahora la plantilla está pensada para **un proyecto por repo**. Los workflows usan el primer `.kicad_pcb` que encuentran en `hardware/` y un solo `hardware/electroniccats_sch.kibot.yaml`, así que en un repo con varias placas (por ejemplo `hardware/Bombercat2/{mainBoard,emvCard,emvReader}`) el CI solo revisa y fabrica una. El script de revisión sí revisa todos los `.kicad_pro` que haya dentro de `hardware/`.

  

### Activar/desactivar DRC y ERC

Las opciones de DRC y ERC están siempre activas predeterminadamente. Para desactivarlas, se deberá modificar el archivo [electroniccats_sch.kibot.yaml](hardware/electroniccats_sch.kibot.yaml) cambiando las siguientes líneas:

```yaml

run_erc: false  # Cambiar a false para desactivar ERC

run_drc: false  # Cambiar a false para desactivar DRC

```

**Workflows disponibles:**
- **DRC y ERC**: Se ejecutan automáticamente en cada `push` y `pull_request` para validar el diseño
- **Archivos de fabricación**: Se generan automáticamente cuando se crea un `release` publicado

## Creación de Release

Al terminar el proyecto y su revisión, se publicará el primer Release.

Para crear un nuevo Release, presiona el botón de "Create a new release".

Una vez creado el Release, podrás ver la creación de los archivos en la sección de Actions.

Al terminar, los archivos serán generados en el mismo release.

## Elementos para mejorar tu `Readme.md`

Los archivos `Readme.md` se crean con el propósito de hacer visualmente agradable un repositorio para los usuarios que visiten nuestro proyecto, puedes utilizar algunos de los siguientes elementos.

### Código
Quoting code, como lo dice su nombre, se utiliza para añadir código y que se separe del texto plano. Debes de agregar el codigo dentro de ` ``` ```` ` , ademas si agregas el nombre del lenguaje inmediatamente despues de las primeras ` ``` ` las funciones se pondran de color diferenciandolas del resto del codigo. Aquí algunos ejemplos. Puedes encontrar los lenguajes aquí:
https://github.com/github/linguist/blob/master/vendor/README.md
```sh
192.168.0.1
cd Downloads
```
  ```diff
- text in red
+ text in green
! text in orange
# text in gray
@@ text in purple (and bold)@@
```

### Hipervínculos

Usa hipervínculos o links para redirigir a los usuarios a páginas donde puedan conocer más acerca de algún tema o concepto en concreto, hay dos formas de hacer esto:

- [Agregando el link en seguida](https://github.com/ElectronicCats/Template-Project-KiCAD-CI) - Con esta forma deberas de seguir el siguiente formato `[Texto](www.url.com)`. El texto que se mostrará en la página principal del Readme será el que se encuentra dentro de los corchetes y el link de la página deberá de ir de manera inmediata a los corchetes dentro de paréntesis.

- [Agregando el link como referencia] - Al igual que otro tipo de formatos de referencia en este agregas el texto que se mostrará en la página principal del repositorio dentro de corchetes `[Texto]` y al final de tu archivo (de preferencia) agregas la referencia de la siguiente manera: `[Texto]:<www.url.com>`, este no se mostrara en el archivo por lo que es una buena forma de mantener un formato y un orden.  

### Tablas

Las tablas que todos conocemos con filas y columnas. El formato para estas tablas se basa en el uso del símbolo `|`, entonces debes de encerrar las palabras como esto: `|Columna1|` (sin la posibilidad de dos | seguidos), para agregar más columnas basta con dar un espacio y repetir el formato, sin embargo, para añadir filas debes de hacer un salto de línea y repetir el formato de columnas, dejándonos una tabla como la siguiente:

|Columna1|Columna2|
|-|-|
|Fila 1 Columna 1|Fila 2 Columna 2|

Nota: Si agregas en la segunda fila guiones (-) harás que la primera fila se convierta en el encabezado de la tabla.

### Imágenes
Puedes añadir imágenes siempre y cuando estas estén en Internet, si quieres agregar una nueva imagen tambien la puedes arrastrar y soltar en el cuadro de texto (en caso de que edites tu `Readme.md`) directo desde GitHub, esto hará que se guarde tu imagen en una carpeta oculta dentro de tu repositorio.
El formato para agregar imagenes es: `![](www.urlimagen.com)`
Si requieres que al hacer click en tu imagen se redirija a otra pagina usa el siguiente formado `[![](www.urldeimagen.com)](https://www.urlaredirigir.com)`
Es importante agregar `https://` , si no te enviara a una página de GitHub que probablemente no exista.

[![](https://electroniccats.com/wp-content/uploads/2018/01/fav.png)](https://www.electroniccats.com)

### Referencias
Es posible que en la wiki hayas visto numeritos como este --->[^1], pero que significan?

No son más que referencias que puedes hacer para hacer saltos de información e ir directo a la referencia haciendo click en el pequeño número.
[^1]: Soy la referencia :))))

### Emojis :trollface: :shipit:
Solo escribe el código del emoji así: `:EMOJICODE:`.
Aqui la lista de los [EMOJICODEs](https://github.com/ikatyang/emoji-cheat-sheet/blob/master/README.md#github-custom-emoji)

### Listas con checkbox
Usa este formato:
```
- [x] GFM task list 1
- [x] GFM task list 2
- [ ] GFM task list 3
    - [ ] GFM task list 3-1
    - [ ] GFM task list 3-2
    - [ ] GFM task list 3-3
- [ ] GFM task list 4
    - [ ] GFM task list 4-1
    - [ ] GFM task list 4-2
  ```
  Y tendras algo asi: 
- [x] GFM task list 1
- [x] GFM task list 2
- [ ] GFM task list 3
    - [ ] GFM task list 3-1
    - [ ] GFM task list 3-2
    - [ ] GFM task list 3-3
- [ ] GFM task list 4
    - [ ] GFM task list 4-1
    - [ ] GFM task list 4-2

### Otros Elementos

![](https://img.shields.io/github/stars/ElectronicCats/Template-Project-KiCAD-CI?style=for-the-badge)
![](https://img.shields.io/github/forks/ElectronicCats/Template-Project-KiCAD-CI?color=green&style=for-the-badge)

Este tipo de indicadores nos pueden ayudar a identificar diferente información relacionada al proyecto, solo los debes de agregar como una imagen y en el URL  pegar el link correspondiente. 
Los ejemplos de arriba fueron generados con la pagina: Shields.io , solo debes de asegurarte que son para GitHub y que tienen el formato `MarkDown`

- Badges,
En caso de que necesites algun referente a alguna empresa o plataforma puedes usar esta pagina: https://dev.to/envoy_/150-badges-for-github-pnk

[![](https://img.shields.io/badge/LinkedIn-0077B5?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/company/electroniccats/?originalSubdomain=mx)

- Estadísticas
Utilizando el projecto de este usuario puedes agregar estadísticas del proyecto como estas:

![This repository Stats](https://github-readme-stats.vercel.app/api/pin?username=ElectronicCats&repo=Template-Project-KiCAD-CI&title_color=fff&icon_color=f9f9f9&text_color=9f9f9f&bg_color=151515)

https://github.com/anuraghazra/github-readme-stats

**NOTA**:Son pocas las tarjetas que puedes utilizar con el proyecto de este usuario para repositorios ya que son más dirigidos a perfiles de GitHub.
 
## Maintainer

<a
href="https://github.com/sponsors/ElectronicCats">

<img  src="https://electroniccats.com/wp-content/uploads/2020/07/Badge_GHS.png"  height="104" />

</a>

Electronic Cats invests time and resources providing this open source design, please support Electronic Cats and open-source hardware by purchasing products from Electronic Cats!

[Agregando el link como referencia]: <https://github.com/ElectronicCats/Template-Project-KiCAD-CI>
