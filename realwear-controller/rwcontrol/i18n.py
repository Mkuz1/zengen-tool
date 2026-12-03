"""Translations for messages produced by the Python side (errors, results).

Everything visible in the window itself is translated in ui/i18n.js.
"""

_lang = "en"

MESSAGES = {
    "en": {
        "adb_missing": "adb was not found. Use “Download ADB” in Settings.",
        "adb_not_at": "adb was not found at {path}",
        "timeout": "The headset did not answer in time ({cmd}).",
        "exit_code": "adb stopped with code {code}",
        "no_device": "No headset is selected. Connect one first.",
        "no_png": "The headset did not return a screenshot.",
        "bad_size": "Could not read the screen size: {out}",
        "launch_failed": "Could not open {pkg}: {out}",
        "unsafe_zip": "Unsafe path in the downloaded archive: {name}",
        "zip_no_adb": "The download finished but adb was not in the archive.",
        "not_on_wifi": "The headset is not on Wi-Fi. Connect it to a network first.",
        "need_ip": "Enter the headset's IP address.",
        "bad_port": "The port must be a number between 1 and 65535.",
        "pair_failed": "Pairing failed: {out}",
        "connect_failed": "Could not connect: {out}",
        "empty_message": "Write a message first.",
        "no_scrcpy": "scrcpy is not installed. Install it with “winget install Genymobile.scrcpy” "
                     "(no admin needed) or use Live view.",
        "only_windows": "This option is only available in the Windows app.",
        "default_title": "Message from PC",
        "dlg_adb": "Select adb.exe",
        "dlg_apk": "Choose an app (APK) to install",
        "dlg_push": "Choose files to send to the headset",
        "dlg_folder": "Choose where to save",
        "dlg_shot": "Save screenshot",
        "quick": [
            "Please call me back",
            "Stand by",
            "Good job, task complete",
            "Return to base",
            "Check your work order",
            "Safety alert: stop work now",
        ],
    },
    "fr": {
        "adb_missing": "adb est introuvable. Utilisez « Télécharger ADB » dans Réglages.",
        "adb_not_at": "adb est introuvable à l'emplacement {path}",
        "timeout": "Le casque n'a pas répondu à temps ({cmd}).",
        "exit_code": "adb s'est arrêté avec le code {code}",
        "no_device": "Aucun casque sélectionné. Connectez-en un d'abord.",
        "no_png": "Le casque n'a pas renvoyé de capture d'écran.",
        "bad_size": "Impossible de lire la taille de l'écran : {out}",
        "launch_failed": "Impossible d'ouvrir {pkg} : {out}",
        "unsafe_zip": "Chemin dangereux dans l'archive téléchargée : {name}",
        "zip_no_adb": "Le téléchargement est terminé mais adb est absent de l'archive.",
        "not_on_wifi": "Le casque n'est pas connecté au Wi-Fi. Connectez-le d'abord à un réseau.",
        "need_ip": "Saisissez l'adresse IP du casque.",
        "bad_port": "Le port doit être un nombre entre 1 et 65535.",
        "pair_failed": "Échec de l'association : {out}",
        "connect_failed": "Connexion impossible : {out}",
        "empty_message": "Écrivez d'abord un message.",
        "no_scrcpy": "scrcpy n'est pas installé. Installez-le avec « winget install Genymobile.scrcpy » "
                     "(sans droits administrateur) ou utilisez la vue en direct.",
        "only_windows": "Cette option n'est disponible que dans l'application Windows.",
        "default_title": "Message du PC",
        "dlg_adb": "Sélectionner adb.exe",
        "dlg_apk": "Choisir une application (APK) à installer",
        "dlg_push": "Choisir les fichiers à envoyer au casque",
        "dlg_folder": "Choisir l'emplacement d'enregistrement",
        "dlg_shot": "Enregistrer la capture d'écran",
        "quick": [
            "Merci de me rappeler",
            "Restez en attente",
            "Bon travail, tâche terminée",
            "Retournez à la base",
            "Vérifiez votre ordre de travail",
            "Alerte sécurité : arrêtez le travail",
        ],
    },
}


def set_lang(lang: str) -> None:
    global _lang
    _lang = lang if lang in MESSAGES else "en"


def get_lang() -> str:
    return _lang


def t(key: str, **kw):
    value = MESSAGES[_lang].get(key, MESSAGES["en"].get(key, key))
    return value.format(**kw) if isinstance(value, str) and kw else value
