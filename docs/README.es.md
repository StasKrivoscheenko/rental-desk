# RentalDesk — gestión de alquiler de equipos

[Українська](../README.md) · [Русский](README.ru.md) · [English](README.en.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Deutsch](README.de.md) · **Español** · [Français](README.fr.md)

Aplicación web para empresas de alquiler: registro común de alquileres, catálogo de equipos, clientes, contratos y actas de entrega. Funciona en su propio ordenador con Windows y los empleados la usan desde el navegador en la red local.

## Funciones

- **Alquileres** — búsqueda, filtros por estado, barra del periodo, exportación a CSV y anulación de una devolución errónea.
- **Equipos** — características, valor, precio por día y estado. Un mismo equipo no se puede alquilar dos veces en las mismas fechas.
- **Clientes** — elección de la lista o búsqueda por teléfono; sus datos se completan con contratos anteriores.
- **Documentos** — contrato de alquiler y acta de entrega para imprimir o guardar en PDF. Los campos vacíos se imprimen como una línea.
- **Usuarios** — administradores y empleados, cambio y restablecimiento de contraseñas.
- **8 idiomas de interfaz** — selector en todas las páginas.

## Inicio rápido

1. Instale [Python 3.11 o posterior](https://www.python.org/downloads/).
2. Haga doble clic en `RentalDesk-panel.cmd`. El primer inicio tarda alrededor de un minuto y necesita internet.
3. Pulse **Iniciar** y después **Abrir el sitio**.
4. Cree la cuenta de administrador.

## Panel del servidor

El panel controla el servidor sin comandos. Puede cerrarlo: el servidor seguirá funcionando.

- inicio, parada, reinicio y estado del servidor;
- acceso desde otros equipos de la red, dirección y puerto;
- copias de seguridad: crear y restaurar;
- actualización del programa desde GitHub con un botón o desde un archivo ZIP. Primero se guarda una copia de la base y, si la nueva versión no arranca, se recupera la anterior;
- nueva contraseña para un usuario que la olvidó;
- registro del servidor.

## Servidor permanente

Para que el servidor se inicie con Windows y haga copias diarias, abra PowerShell como administrador en la carpeta del programa y ejecute el comando siguiente. Después use el acceso directo **RentalDesk - сервер** del escritorio. La base estará en `C:\ProgramData\RentalDesk`, separada de la que hay en la carpeta del programa.

```powershell
powershell -ExecutionPolicy Bypass -File .\install_server.ps1
```

### Actualizar una versión instalada

En el panel pulse **Buscar actualizaciones**: si en GitHub hay una versión más nueva, el panel la descarga e instala. Sin internet, pulse **Actualizar desde archivo…** y elija el ZIP. Las versiones se comparan por el número de `rentaldesk/version.py`, así que auméntelo en cada publicación. Si la versión instalada es anterior a la 2.0, ejecute una vez `update_server.ps1` como administrador desde la carpeta de la nueva versión. El archivo lo crea `package_server.ps1`.

## Idiomas

Cada usuario elige el idioma en su navegador; el predeterminado se define en el panel. El contrato y el acta están siempre en ucraniano porque son textos legales. Para añadir un idioma, cree `rentaldesk/locales/<código>.json` siguiendo los existentes y añada una línea a `LANGUAGES` en `rentaldesk/i18n.py`.

## Seguridad

El programa está pensado para una red local y usa HTTP. No exponga su puerto a internet. La base contiene datos personales: no suba `rentals.sqlite3`, `backups` ni `config.json` al repositorio.

## Para desarrolladores

`demo_data.py` añade datos de ejemplo y `demo_data.py --remove` los quita. Las pruebas usan bases temporales:

```powershell
.venv\Scripts\python -m unittest discover tests
```

### Estructura

| | |
| --- | --- |
| `rentaldesk/` | lógica del sitio y traducciones |
| `templates/`, `static/` | páginas, estilos y scripts |
| `server_manager.py`, `server_admin.py` | panel del servidor y su lógica |
| `contract_template.md` | texto del contrato y del acta |
| `*.ps1`, `backup_db.py`, `restore_db.py` | instalación, actualización y copias |
