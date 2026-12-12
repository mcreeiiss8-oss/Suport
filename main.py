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
        super().__init__(command_prefix="!", intents=intents)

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

    @discord.ui.button(label="Suporte Offline", style=discord.ButtonStyle.secondary, emoji="🔴", custom_id="suporte_plantao_offline")
    async def suporte_offline(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not pode_usar_staff(interaction.user):
            return await interaction.response.send_message(
                "❌ Apenas **Suporte**, **ADM**, **Gerente** e **Dono** podem usar este painel.",
                ephemeral=True,
            )
        plantao = carregar_json(ARQUIVO_PLANTAO_SUP, {})
        plantao[str(interaction.user.id)] = False
        salvar_json(ARQUIVO_PLANTAO_SUP, plantao)
        await interaction.response.send_message(
            "🔴 Você agora está **OFFLINE** no plantão de suporte e não receberá tickets.",
            ephemeral=True,
        )


class TicketPrivadoView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Fechar Ticket", style=discord.ButtonStyle.red, emoji="🔒", custom_id="ticket_suporte_fechar")
    async def fechar_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not pode_usar_staff(interaction.user):
            return await interaction.response.send_message(
                "❌ Apenas **Suporte**, **ADM**, **Gerente** e **Dono** podem fechar este ticket.",
                ephemeral=True,
            )
        await interaction.response.send_message("🔒 Fechando ticket de suporte em 5 segundos...")
        await asyncio.sleep(5)
        await apagar_canal_seguro(interaction.channel)


class PainelAbrirTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Abrir Ticket", style=discord.ButtonStyle.blurple, emoji="🎫", custom_id="ticket_suporte_abrir")
    async def abrir_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        usuario = interaction.user

        canal_existente = discord.utils.get(guild.text_channels, topic=f"ticket_user:{usuario.id}")
        if canal_existente:
            return await interaction.response.send_message(
                f"❌ Você já possui um ticket aberto: {canal_existente.mention}",
                ephemeral=True,
            )

        donos, suporte_sorteado = buscar_donos_e_suporte_ticket(guild)

        ov = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True),
            usuario: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }

        for cargo in guild.roles:
            if any(palavra in cargo.name.lower() for palavra in CARGOS_SUPORTE + ("mediador", "gerente", "adm", "admin")):
                ov[cargo] = discord.PermissionOverwrite(read_messages=False)

        for d in donos:
            ov[d] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        if suporte_sorteado:
            ov[suporte_sorteado] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        nome_canal = f"ticket-{usuario.name[:12]}".lower().replace(" ", "-")
        canal = await guild.create_text_channel(
            name=nome_canal,
            overwrites=ov,
            topic=f"ticket_user:{usuario.id}",
        )

        mencoes = [usuario.mention]
        mencoes.extend(d.mention for d in donos)
        if suporte_sorteado:
            mencoes.append(suporte_sorteado.mention)

        emb = discord.Embed(
            title="🎫 ATENDIMENTO DE SUPORTE • ORG STORM 7",
            description=(
                f"Olá {usuario.mention}! Explique sua dúvida ou problema abaixo que a equipe já vai te atender.\n\n"
                f"🎧 **Suporte Sorteado:** {suporte_sorteado.mention if suporte_sorteado else '⚠️ Nenhum suporte online no momento'}\n"
                f"👑 **Dono da Org:** {', '.join(d.mention for d in donos) if donos else 'Não definido'}"
            ),
            color=discord.Color.teal(),
        )
        if URL_LOGO_STORM.startswith("http"):
            emb.set_thumbnail(url=URL_LOGO_STORM)

        await canal.send(content=" ".join(mencoes), embed=emb, view=TicketPrivadoView())
        await interaction.response.send_message(f"✅ Seu ticket foi aberto: {canal.mention}", ephemeral=True)


@bot.event
async def on_ready():
    for g in bot.guilds:
        try:
            await corrigir_bloqueios_staff(g)
        except Exception as e:
            print(f"Erro ao ajustar permissões em {g.name}: {e}", flush=True)
        bot.tree.copy_global_to(guild=g)
        await bot.tree.sync(guild=g)
    print(f"🎧 SUPORTE STORM 7 {bot.user} online!", flush=True)


@bot.tree.command(name="aviso", description="[SUPORTE/ADM/GERENTE/DONO] Envia um aviso oficial formatado pelo bot")
@apenas_staff()
@app_commands.describe(
    titulo="Título do aviso (ex: NOVIDADES NA ORG ⚡)",
    mensagem="Texto do aviso (use \\n para pular linha)",
    canal="Canal onde o aviso será postado (se vazio, posta neste canal)",
    mencionar="Escolha se deseja marcar @everyone ou @here",
)
@app_commands.choices(
    mencionar=[
        app_commands.Choice(name="Não mencionar ninguém", value="nenhum"),
        app_commands.Choice(name="Mencionar @everyone", value="everyone"),
        app_commands.Choice(name="Mencionar @here", value="here"),
    ]
)
async def aviso_cmd(
    i: discord.Interaction,
    titulo: str,
    mensagem: str,
    canal: discord.TextChannel = None,
    mencionar: str = "nenhum",
):
    destino = canal or i.channel
    texto_formatado = mensagem.replace("\\n", "\n")

    emb = discord.Embed(
        title=f"📢 {titulo.strip()}",
        description=texto_formatado,
        color=discord.Color.gold(),
    )
    if URL_LOGO_STORM.startswith("http"):
        emb.set_thumbnail(url=URL_LOGO_STORM)
    emb.set_footer(text=f"ORG STORM 7 ⚡ • Enviado por {i.user.display_name}")

    conteudo_mencao = None
    allowed = discord.AllowedMentions.none()
    if mencionar == "everyone":
        conteudo_mencao = "@everyone"
        allowed = discord.AllowedMentions(everyone=True)
    elif mencionar == "here":
        conteudo_mencao = "@here"
        allowed = discord.AllowedMentions(everyone=True)

    await destino.send(content=conteudo_mencao, embed=emb, allowed_mentions=allowed)
    await i.response.send_message(f"✅ Aviso publicado com sucesso em {destino.mention}!", ephemeral=True)


@bot.tree.command(name="painel-suporte", description="[SUPORTE/ADM/GERENTE/DONO] Cria o painel Online/Offline de suporte")
@apenas_staff()
async def painel_suporte(i: discord.Interaction):
    emb = discord.Embed(
        title="🎧 PLANTÃO DE SUPORTE • STORM 7",
        description=(
            "Painel para **Suporte** marcar presença no servidor.\n"
            "• Clique em **🟢 Suporte Online** para receber tickets de atendimento\n"
            "• Clique em **🔴 Suporte Offline** quando sair\n"
            "• Base da hierarquia: mostre seu valor para subir!"
        ),
        color=discord.Color.teal(),
    )
    if URL_LOGO_STORM.startswith("http"):
        emb.set_thumbnail(url=URL_LOGO_STORM)
    await i.response.send_message(embed=emb, view=PainelSuporteView())


@bot.tree.command(name="painel-ticket", description="[SUPORTE/ADM/GERENTE/DONO] Posta o painel de Ticket de Suporte")
@apenas_staff()
async def painel_ticket(i: discord.Interaction):
    emb = discord.Embed(
        title="🎫 CENTRAL DE SUPORTE • ORG STORM 7",
        description=(
            "Precisa de ajuda, tem dúvidas ou quer reportar algo?\n"
            "Clique no botão **`🎫 Abrir Ticket`** abaixo para iniciar um atendimento privado com nossa equipe!"
        ),
        color=discord.Color.blurple(),
    )
    if URL_LOGO_STORM.startswith("http"):
        emb.set_thumbnail(url=URL_LOGO_STORM)
    await i.response.send_message(embed=emb, view=PainelAbrirTicketView())


@bot.command(name="sync")
async def sync_cmd(ctx):
    if not pode_usar_staff(ctx.author):
        return await ctx.send("❌ Apenas **Suporte**, **ADM**, **Gerente** e **Dono** podem usar este comando.")
    bot.tree.copy_global_to(guild=ctx.guild)
    await bot.tree.sync(guild=ctx.guild)
    await ctx.send("✅ Comandos sincronizados!")


manter_vivo()
bot.run(os.environ.get("TOKEN"))
