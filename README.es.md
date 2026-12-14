**Español** · [English](README.md)

![github-profile-galaxy](assets/banner.png)

# GitHub Profile Galaxy

Un README de perfil de GitHub que se vuelve a dibujar solo cada día con tus repositorios públicos.

![Ejemplo de las tarjetas: una galaxia donde cada estrella brillante es un repositorio, seis tarjetas de proyectos y botones de enlaces](assets/example.png)

<sub>Ejemplo hecho con datos inventados de un usuario imaginario. Míralo funcionando: [github.com/valalfuzzi](https://github.com/valalfuzzi)</sub>

## El problema que resuelve

Un README de perfil se queda viejo a la semana de escribirlo. Publicas un proyecto nuevo y tu sección de «mis proyectos» sigue mostrando lo del año pasado hasta que te acuerdas de editarla a mano.

## Qué incluye

- Una galaxia donde cada estrella brillante es uno de tus repositorios, más grande mientras más estrellas tenga.
- Tarjetas de tus 6 proyectos principales, con descripción, temas y un anillo de lenguajes.
- Una tarjeta de lenguajes, botones de enlaces y una línea de números (repos, estrellas, contribuciones, racha más larga, seguidores).

Una GitHub Action lo reconstruye todo una vez al día.

## Cómo configurarlo

1. Haz clic en **Use this template** → **Create a new repository**. Ponle exactamente tu nombre de usuario de GitHub y déjalo público. (GitHub muestra ese repositorio en tu página de perfil.)
2. Edita `profile.json`: tu nombre, una frase sobre ti, enlaces, colores y títulos de las secciones. Escribe tu presentación en `README.template.md`.
3. Abre la pestaña **Actions** → **Refresh profile cards** → **Run workflow**. Si Actions está apagado, actívalo primero.

**Sabrás que funcionó cuando** tu página de perfil muestre la galaxia. Esa primera corrida reemplaza este README por tu perfil, y de ahí en adelante se actualiza cada día a las 06:00 UTC.

¿Quieres verlo antes en tu computadora? Corre `python3 scripts/build.py` (Python 3.9 o más nuevo, y `GITHUB_TOKEN` configurado o el comando `gh` con sesión iniciada). Escribe `README.md` y `assets/` ahí mismo.

## Es seguro porque…

Solo lee datos públicos de GitHub y solo escribe en su propio repositorio. La Action tiene un único permiso, `contents: write`, que le deja guardar `README.md` y las imágenes de `assets/` en este repo. Usa el token temporal que GitHub crea en cada corrida, así que no tienes que agregar ninguna llave. Además solo corre en un repo con tu nombre de usuario, así que una copia con otro nombre nunca reemplaza su propio README.

<details>
<summary>Detalles técnicos</summary>

- **Stack:** solo la librería estándar de Python. Una consulta GraphQL a GitHub, SVG escritos como texto y animaciones CSS que se apagan para quien prefiere menos movimiento.
- **Usuario:** `$PROFILE_USERNAME`, después `profile.json`, después el dueño del repo (en Actions), después `gh api user`.
- **Sin internet:** `python3 scripts/build.py --data respuesta-guardada.json` arma todo desde una respuesta guardada de la API.
- **Límites:** lee tus primeros 100 repos públicos que no son forks. La galaxia nombra los 8 con cambios más recientes. GitHub guarda en caché las imágenes del README, así que una actualización puede tardar unos minutos en verse.
- **Pruebas:** `python3 -m unittest discover -s tests`, sin red, con datos inventados en `tests/fixtures/`.

</details>

## Preguntas

- Lo comparto tal cual: abre un issue y lo miro cuando pueda.
- Licencia MIT.

## Más herramientas así

Publico herramientas gratis como esta en mi newsletter, [Val en Nerd Heart](https://valatnerdheart.substack.com).

## Quién lo hizo

Lo hice yo, [Valeria Alfuzzi](https://www.valeriaalfuzzi.com), consultora de Notion y arquitecta de sistemas con IA en [Nerd Heart](https://nerdheart.net). Si quieres algo así para tu negocio, o tienes una idea para mejorarlo, escríbeme a [team@nerdheart.net](mailto:team@nerdheart.net) o pasa por [valeriaalfuzzi.com](https://www.valeriaalfuzzi.com).
