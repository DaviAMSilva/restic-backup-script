import argparse
import os
import subprocess
import sys
import time
from datetime import timedelta

from discord_webhook import DiscordEmbed, DiscordWebhook
from dotenv import load_dotenv


parser = argparse.ArgumentParser(description="Realiza backup usando o restic")
parser.add_argument("env_file", nargs="?", default=None, help="Caminho opcional para o arquivo .env")
parser.add_argument("--comandos", action="store_true", help="Exibe os comandos que serão utilizados e encerra")
args = parser.parse_args()


TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
COLORS = {
    "SUCESSO": "00ff00",
    "AVISO": "ffff00",
    "ERRO": "ff0000",
    "IGNORADO": "0000ff",
    "INEXISTENTE": "a0a0a0",
}



# Carregando informações do ambiente
try:
    # MARK: env
    if args.env_file and not os.path.exists(args.env_file):
        raise FileNotFoundError(f"O arquivo '{args.env_file}' não existe")

    load_dotenv(dotenv_path=args.env_file)

    RESTIC_PASSWORD = os.getenv("RESTIC_PASSWORD", "").strip()
    DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "").strip()
    DISCORD_USER = os.getenv("DISCORD_USER", "").strip()

    DISCORD_AUTHOR = os.getenv("DISCORD_AUTHOR", "Restic").strip()
    DISCORD_TITLE = os.getenv("DISCORD_TITLE", "Backup Restic").strip()
    DISCORD_MESSAGE = os.getenv("DISCORD_MESSAGE", "Backup Restic Concluído").strip()
    DISCORD_LINK = os.getenv("DISCORD_LINK", "https://restic.net").strip()
    DISCORD_ICON = os.getenv("DISCORD_ICON", "https://restic.readthedocs.io/en/latest/_static/logo.png").strip()

    BACKUP_REPO = os.getenv("BACKUP_REPO", "").strip()
    INCLUDE_LIST = os.getenv("INCLUDE_LIST", "").strip()
    EXCLUDE_LIST = os.getenv("EXCLUDE_LIST", "").strip()

    # Não é uma solução perfeita, mas funciona na maior parte
    BACKUP_EXTRA_ARGS = os.getenv("BACKUP_EXTRA_ARGS", "").strip().split(" ")
    CHECK_EXTRA_ARGS = os.getenv("CHECK_EXTRA_ARGS", "").strip().split(" ")
    FORGET_EXTRA_ARGS = os.getenv("FORGET_EXTRA_ARGS", "").strip().split(" ")
    STATS_EXTRA_ARGS = os.getenv("STATS_EXTRA_ARGS", "").strip().split(" ")

    PRE_BACKUP = os.getenv("PRE_BACKUP", "").strip()
    POST_BACKUP = os.getenv("POST_BACKUP", "").strip()

    KEEP_LAST = os.getenv("KEEP_LAST", "").strip()
    KEEP_HOURLY = os.getenv("KEEP_HOURLY", "").strip()
    KEEP_DAILY = os.getenv("KEEP_DAILY", "").strip()
    KEEP_WEEKLY = os.getenv("KEEP_WEEKLY", "").strip()
    KEEP_MONTHLY = os.getenv("KEEP_MONTHLY", "").strip()
    KEEP_YEARLY = os.getenv("KEEP_YEARLY", "").strip()
    KEEP_TAG = os.getenv("KEEP_TAG", "").strip()
except Exception:
    print(f"[{time.strftime(TIME_FORMAT)}] Algo deu errado com as variáveis de ambiente", file=sys.stderr)
    sys.exit(1)



# Envia uma mensagem de aviso sobre backup para um webhook do Discord,
# contendo informações de erros e avisos se necessário
# MARK: send_to_discord
def send_to_discord(timings, output, stats_output):
    duration = str(timedelta(seconds=timings["end"] - timings["start"]))

    webhook = DiscordWebhook(url=DISCORD_WEBHOOK, title=DISCORD_TITLE)



    embed_info = DiscordEmbed(title=DISCORD_MESSAGE, color=COLORS["SUCESSO"])
    embed_info.set_author(name=DISCORD_AUTHOR, url=DISCORD_LINK, icon_url=DISCORD_ICON)
    embed_info.add_embed_field(name="Início", value=time.strftime(TIME_FORMAT, time.localtime(timings['start'])))
    embed_info.add_embed_field(name="Fim", value=time.strftime(TIME_FORMAT, time.localtime(timings['end'])))
    embed_info.add_embed_field(name="Duração", value=f"{duration}")

    embed_info.set_description("```\n" + stats_output["stdout"].replace("\n\n", "\n")[:1024] + "\n" + stats_output["stderr"].replace("\n\n", "\n")[:1024] + "```")



    # Algo deu errado e portanto dê um ping para chamar a atenção do usuário
    if DISCORD_USER and (stats_output["stderr"] or not (
        (output["pre_backup"]["status"] == "SUCESSO" or output["pre_backup"]["status"] == "INEXISTENTE") and
        output["unlock"]["status"] == "SUCESSO" and
        output["backup"]["status"] == "SUCESSO" and
        output["check"]["status"] == "SUCESSO" and
        output["forget"]["status"] == "SUCESSO" and
        (output["post_backup"]["status"] == "SUCESSO" or output["post_backup"]["status"] == "INEXISTENTE")
    )):
        webhook.set_content(f"Chamando {DISCORD_USER} para investigar!!!")



    if timings["stats"]:
        embed_info.set_timestamp(timings["stats"])



    webhook.add_embed(embed_info)



    for key in output.keys():
        if output[key]["status"] != "SUCESSO" and output[key]["status"] != "INEXISTENTE":
            embed = DiscordEmbed(title=f"Comando 'restic {key}' finalizado como {output[key]['status']}", color=COLORS[output[key]['status']])
            embed.set_author(name=DISCORD_AUTHOR, url=DISCORD_LINK, icon_url=DISCORD_ICON)

            embed.set_description("```" + "\n" + " ".join(output[key]["command"]) + "\n" + output[key]["text"]["stdout"][:1024] + "\n" + output[key]["text"]["stderr"][:1024] + "```")

            if timings[key]:
                embed.set_timestamp(timings[key])

            webhook.add_embed(embed)

    webhook.execute()



# Roda um comando especificado e retorna a saída de stdout e stderr
# MARK: run_command
def run_command(command, env=None):
    stdout_lines = []
    stderr_lines = []

    with subprocess.Popen(" ".join(command), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True, env=env) as process:
        assert process.stdout
        assert process.stderr

        for stdout_line in iter(process.stdout.readline, ""):
            print(stdout_line, end="")
            stdout_lines.append(stdout_line)

        for stderr_line in iter(process.stderr.readline, ""):
            print(stderr_line, end="")
            stderr_lines.append(stderr_line)

        process.stdout.close()
        process.stderr.close()
        return_code = process.wait()

        if return_code != 0:
            raise subprocess.CalledProcessError(return_code, command, output="".join(stdout_lines), stderr="".join(stderr_lines))

        return {"stdout": "\n".join(stdout_lines), "stderr": "\n".join(stderr_lines)}



# MARK: main
def main():
    # Comandos a serem utilizados
    pre_backup_command = [PRE_BACKUP]

    unlock_command = ["restic", "unlock", "--repo", BACKUP_REPO]

    backup_command = [
        "restic", "backup", "--repo", BACKUP_REPO,
        "--files-from", INCLUDE_LIST,
        "--exclude-file", EXCLUDE_LIST,
    ] + BACKUP_EXTRA_ARGS

    forget_command = ["restic", "forget", "--repo", BACKUP_REPO] + [
        arg
        for flag, value in (
            ("--keep-last", KEEP_LAST),
            ("--keep-hourly", KEEP_HOURLY),
            ("--keep-daily", KEEP_DAILY),
            ("--keep-weekly", KEEP_WEEKLY),
            ("--keep-monthly", KEEP_MONTHLY),
            ("--keep-yearly", KEEP_YEARLY),
            ("--keep-tag", KEEP_TAG),
        )
        if value
        for arg in (flag, value)
    ] + FORGET_EXTRA_ARGS

    check_command = ["restic", "check", "--repo", BACKUP_REPO] + CHECK_EXTRA_ARGS

    stats_command = ["restic", "stats", "--repo", BACKUP_REPO] + STATS_EXTRA_ARGS

    post_backup_command = [POST_BACKUP]



    # Se for utilizado o parâmetro '--comandos' exibir todos os comandos que o script iria utilizar
    if args.comandos:
        print("PRE_BACKUP:  " + " ".join(pre_backup_command))
        print("UNLOCK:      " + " ".join(unlock_command))
        print("BACKUP:      " + " ".join(backup_command))
        print("CHECK:       " + " ".join(check_command))
        print("FORGET:      " + " ".join(forget_command))
        print("STATS:       " + " ".join(stats_command))
        print("POST_BACKUP: " + " ".join(post_backup_command))

        sys.exit(0)



    output = {
        "pre_backup": {"status": "INEXISTENTE", "command": pre_backup_command, "text": { "stdout": "", "stderr": ""}},
        "unlock": {"status": "IGNORADO", "command": unlock_command, "text": { "stdout": "", "stderr": ""}},
        "backup": {"status": "IGNORADO", "command": backup_command, "text": { "stdout": "", "stderr": ""}},
        "check": {"status": "IGNORADO", "command": check_command, "text": { "stdout": "", "stderr": ""}},
        "forget": {"status": "IGNORADO", "command": forget_command, "text": { "stdout": "", "stderr": ""}},
        "post_backup": {"status": "INEXISTENTE", "command": post_backup_command, "text": { "stdout": "", "stderr": ""}},
    }

    timings: dict[str, float | None] = {
        "start": None,
        "pre_backup": None,
        "unlock": None,
        "backup": None,
        "check": None,
        "forget": None,
        "stats": None,
        "post_backup": None,
        "end": None,
    }



    # Carregando a senha
    env = os.environ.copy()
    env["RESTIC_PASSWORD"] = RESTIC_PASSWORD



    timings["start"] = time.time()



    # Executando todos os comandos
    try:
        print(f"[{time.strftime(TIME_FORMAT)}] Começando backup...")

        if PRE_BACKUP:
            # MARK: PRE_BACKUP
            print(f"[{time.strftime(TIME_FORMAT)}] Executando comando pré-backup...")
            print(" ".join(pre_backup_command))
            timings["pre_backup"] = time.time()
            output["pre_backup"]["text"] = run_command(pre_backup_command, env=env)
            output["pre_backup"]["status"] = "SUCESSO"

        # Boa prática de desbloquear o repositório no início de uma operação
        # MARK: UNLOCK
        print(f"[{time.strftime(TIME_FORMAT)}] Desbloqueando repositório...")
        print(" ".join(unlock_command))
        timings["unlock"] = time.time()
        output["unlock"]["text"] = run_command(unlock_command, env=env)
        output["unlock"]["status"] = "SUCESSO"

        # MARK: BACKUP
        print(f"[{time.strftime(TIME_FORMAT)}] Realizando backup...")
        print(" ".join(backup_command))
        timings["backup"] = time.time()
        output["backup"]["text"] = run_command(backup_command, env=env)
        output["backup"]["status"] = "SUCESSO"

        # MARK: CHECK
        print(f"[{time.strftime(TIME_FORMAT)}] Verificando integridade do repositório...")
        print(" ".join(check_command))
        timings["check"] = time.time()
        output["check"]["text"] = run_command(check_command, env=env)
        output["check"]["status"] = "SUCESSO"

        # MARK: FORGET
        print(f"[{time.strftime(TIME_FORMAT)}] Limpando snapshots antigas...")
        print(" ".join(forget_command))
        timings["forget"] = time.time()
        output["forget"]["text"] = run_command(forget_command, env=env)
        output["forget"]["status"] = "SUCESSO"
    except subprocess.CalledProcessError as e:
        e_output = {"stdout": e.stdout, "stderr": e.stderr}
        e_type = e.cmd[1]

        # Se houver um erro, mas for no comando 'check' ou o código de retorno é 3 marcar como apenas um aviso
        # https://restic.readthedocs.io/en/stable/075_scripting.html#exit-codes
        output[e_type]["text"] = e_output
        output[e_type]["status"] = "AVISO" if (e_type == "check" or e.returncode == 3) else "ERRO"

    timings["end"] = time.time()



    # Consegue estatísticas do repositório para serem exibidas na mensagem
    try:
        # MARK: STATS
        timings["stats"] = time.time()
        print(f"[{time.strftime(TIME_FORMAT)}] Conseguindo estatísticas")
        print(" ".join(stats_command))
        stats_output = run_command(stats_command, env=env)
    except subprocess.CalledProcessError as e:
        stats_output = {"stdout": e.stdout, "stderr": e.stderr}



    # É necessário executar o comando pós-backup de maneira separada
    try:
        if POST_BACKUP:
            # MARK: POST_BACKUP
            print(f"[{time.strftime(TIME_FORMAT)}] Executando comando pós-backup...")
            print(" ".join(post_backup_command))
            timings["post_backup"] = time.time()
            output["post_backup"]["text"] = run_command(post_backup_command, env=env)
            output["post_backup"]["status"] = "SUCESSO"
    except subprocess.CalledProcessError as e:
        output["post_backup"]["text"] = {"stdout": e.stdout, "stderr": e.stderr}
        output["post_backup"]["status"] = "ERRO"



    send_to_discord(timings, output, stats_output)



    print(f"[{time.strftime(TIME_FORMAT)}] Backup concluído")



if __name__ == "__main__":
    main()
