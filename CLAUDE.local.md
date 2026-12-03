# Notas locales de este PC (no versionadas)

- Python de la Microsoft Store en Windows: correr pytest con `-p no:faulthandler`. El aviso «Windows fatal exception:
  access violation» que imprimen los procesos en paralelo es ruido del faulthandler, no un fallo:

  ```console
  .\.venv\Scripts\python.exe -m pytest -q -p no:faulthandler -n auto
  ```

- `git` no está en el PATH: usar el de GitHub Desktop,
  `%LOCALAPPDATA%\GitHubDesktop\app-<versión>\resources\app\git\cmd\git.exe` (la carpeta `app-*` más reciente). El push
  desde la terminal no tiene credenciales: el usuario lo hace desde GitHub Desktop.
