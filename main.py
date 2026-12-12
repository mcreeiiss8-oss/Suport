import asyncio
import json
import os
import random
from threading import Thread
import discord
from discord import app_commands
from discord.ext import commands
from flask import Flask

# Cole aqui o link direto (https://...) da logo da STORM para aparecer no canto direito do painel
URL_LOGO_STORM = ""

ARQUIVO_PLANTAO_SUP = "plantao_suporte.json"

CARGOS_SUPORTE = ("suporte",)
PALAVRAS_STAFF = ("suporte", "adm", "admin", "administrador", "gerente", "dono", "staff")


def carregar_json(caminho: str, padrao):
    if os.path.exists(caminho):
        try:
            with open(caminho, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return padrao
    return padrao


def salvar_json(caminho: str, dados):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


def eh_dono(membro: discord.Member) -> bool:
    if membro.guild.owner_id == membro.id:
        return True
    return any("dono" in cargo.name.lower() for cargo in membro.roles)


def eh_adm_ou_gerente(membro: discord.Member) -> bool:
    if eh_dono(membro) or membro.guild_permissions.administrator:
        return True
    return any(
        any(p in cargo.name.lower() for p in ("adm", "admin", "administrador", "gerente"))
        for cargo in membro.roles
    )


def eh_suporte(membro: discord.Member) -> bool:
    return any(palavra in cargo.name.lower() for cargo in membro.roles for palavra in CARGOS_SUPORTE)


def pode_usar_staff(membro) -> bool:
    if not isinstance(membro, discord.Member):
        return False
    return eh_dono(membro) or eh_adm_ou_gerente(membro) or eh_suporte(membro)


async def corrigir_bloqueios_staff(guild: discord.Guild):
    """Remove bloqueios deixados por outros bots/cargos para Suporte, ADM, Gerente e Dono."""
    cargos_staff = [
        r for r in guild.roles
        if not r.is_default() and any(p in r.name.lower() for p in PALAVRAS_STAFF)
    ]
    membros_staff = [
        m for m in guild.members
        if not m.bot and pode_usar_staff(m)
    ]

    for canal in guild.channels:
        if isinstance(canal, discord.CategoryChannel):
            continue
        if canal.name.startswith("ticket-"):
            continue

        for cargo in cargos_staff:
            ov = canal.overwrites_for(cargo)
            mudou = False
            if ov.view_channel is False:
                ov.view_channel = True
                mudou = True
            if ov.read_messages is False:
                ov.read_messages = True
                mudou = True
            if ov.send_messages is False:
                ov.send_messages = True
                mudou = True
            if mudou:
                await canal.set_permissions(cargo, overwrite=ov)

        for membro in membros_staff:
            ov = canal.overwrites_for(membro)
            mudou = False
            if ov.view_channel is False:
                ov.view_channel = True
                mudou = True
            if ov.read_messages is False:
                ov.read_messages = True
                mudou = True
            if ov.send_messages is False:
                ov.send_messages = True
                mudou = True
            if mudou:
                await canal.set_permissions(membro, overwrite=ov)


def buscar_donos_e_suporte_ticket(guild: discord.Guild) -> tuple[list[discord.Member], discord.Member | None]:
    plantao_sup = carregar_json(ARQUIVO_PLANTAO_SUP, {})
    donos = []
    suportes_disponiveis = []

    for membro in guild.members:
        if membro.bot:
            continue
        if eh_dono(membro):
            donos.append(membro)
            continue
        if eh_suporte(membro) and membro.status != discord.Status.offline and plantao_sup.get(str(membro.id), False):
            suportes_disponiveis.append(membro)

    suporte_sorteado = random.choice(suportes_disponiveis) if suportes_disponiveis else None
    return donos, suporte_sorteado


app = Flask("")


@app.route("/")
def home():
    return "Bot Suporte STORM 7 Online!"


def manter_vivo():
    Thread(
        target=lambda: app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080))),
        daemon=True,
    ).start()


intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True


class SuporteBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!ff ", intents=intents)

    async def setup_hook(self):
        self.add_view(PainelSuporteView())
        self.add_view(PainelAbrirTicketView())
        self.add_view(TicketPrivadoView())


bot = SuporteBot()


def apenas_staff():
    async def predicate(interaction: discord.Interaction) -> bool:
        if pode_usar_staff(interaction.user):
            return True
        raise app_commands.CheckFailure("❌ Apenas **Suporte**, **ADM**, **Gerente** e **Dono** podem usar este comando.")
    return app_commands.check(predicate)


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    msg = str(error) if isinstance(error, app_commands.CheckFailure) and str(error) else "❌ Você não tem permissão para usar este comando."
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)


async def apagar_canal_seguro(canal: discord.abc.GuildChannel | None):
    if canal is None:
        return
    try:
        await canal.delete()
    except discord.NotFound:
        pass


class PainelSuporteView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Suporte Online", style=discord.ButtonStyle.green, emoji="🟢", custom_id="suporte_plantao_online")
    async def suporte_online(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not pode_usar_staff(interaction.user):
            return await interaction.response.send_message(
                "❌ Apenas **Suporte**, **ADM**, **Gerente** e **Dono** podem usar este painel.",
                ephemeral=True,
            )
        plantao = carregar_json(ARQUIVO_PLANTAO_SUP, {})
        plantao[str(interaction.user.id)] = True
        salvar_json(ARQUIVO_PLANTAO_SUP, plantao)
        await interaction.response.send_message(
            "🟢 Você agora está **ONLINE** como Suporte! Você entrará no sorteio de tickets de atendimento.",
            ephemeral=True,
        )

    @discord.ui.button(label="Suporte Offline", style=discord.ButtonStyle.secondary, emoji="🔴", custom_id="suporte_
