import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sqlite3
from datetime import datetime, timedelta
import io
import base64
from fpdf import FPDF
import tempfile
import os

# ==================== CONFIGURAÇÃO DO BANCO DE DADOS ====================
# Configuração do caminho do banco de dados para funcionar no Docker e local
if os.path.exists('/app/data/tonner_hmpb.db'):
    DB_PATH = '/app/data/tonner_hmpb.db'
else:
    DB_PATH = 'tonner_hmpb.db'

# Configuração da página
st.set_page_config(
    page_title="Dashboard de Tonner - HMPB",
    page_icon="🖨️",
    layout="wide"
)

# Estilo CSS personalizado
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(90deg, #1e3c72 0%, #2a5298 100%);
        padding: 1rem;
        border-radius: 10px;
        color: white;
        text-align: center;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 10px;
        text-align: center;
        box-shadow: 2px 2px 5px rgba(0,0,0,0.1);
    }
    .edit-form {
        background-color: #f8f9fa;
        padding: 1rem;
        border-radius: 10px;
        border-left: 4px solid #2a5298;
    }
</style>
""", unsafe_allow_html=True)

# ==================== INICIALIZAR BANCO DE DADOS ====================
def init_database():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS trocas_tonner (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        setor TEXT,
        data TEXT,
        modelo TEXT,
        n_os TEXT,
        solicitante TEXT,
        tecnico TEXT,
        contador INTEGER,
        data_registro TEXT
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS estoque_tonner (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        modelo TEXT NOT NULL,
        quantidade INTEGER DEFAULT 0,
        quantidade_minima INTEGER DEFAULT 5,
        localizacao TEXT,
        ultima_atualizacao TEXT,
        observacoes TEXT
    )''')
    
    c.execute("SELECT COUNT(*) FROM estoque_tonner")
    count = c.fetchone()[0]
    
    if count == 0:
        estoque_inicial = [
            ("203", 10, 5, "Prateleira A1", datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Tonner modelo 203"),
            ("201", 8, 5, "Prateleira A2", datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Tonner modelo 201"),
            ("Phantom Toner", 5, 3, "Prateleira B1", datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Tonner Pantum"),
            ("Cilindro", 4, 2, "Prateleira B2", datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Cilindro para impressora")
        ]
        
        for item in estoque_inicial:
            c.execute('''INSERT INTO estoque_tonner 
                         (modelo, quantidade, quantidade_minima, localizacao, ultima_atualizacao, observacoes)
                         VALUES (?, ?, ?, ?, ?, ?)''', item)
    
    conn.commit()
    conn.close()

init_database()

# ==================== FUNÇÕES TROCAS ====================
def load_data():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM trocas_tonner ORDER BY data DESC", conn)
    conn.close()
    return df

def save_data(setor, data, modelo, n_os, solicitante, tecnico, contador):
    """Salva a troca e dá baixa no estoque"""
    # Primeiro, salva a troca
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''INSERT INTO trocas_tonner 
                 (setor, data, modelo, n_os, solicitante, tecnico, contador, data_registro)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
              (setor, data, modelo, n_os, solicitante, tecnico, contador, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()
    
    # Depois, tenta dar baixa no estoque
    sucesso, mensagem = baixar_estoque_por_modelo(modelo, 1)
    if not sucesso:
        return False, mensagem
    
    return True, mensagem

def update_data(id, setor, data, modelo, n_os, solicitante, tecnico, contador):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''UPDATE trocas_tonner 
                 SET setor = ?, data = ?, modelo = ?, n_os = ?, 
                     solicitante = ?, tecnico = ?, contador = ?, data_registro = ?
                 WHERE id = ?''',
              (setor, data, modelo, n_os, solicitante, tecnico, contador, 
               datetime.now().strftime("%Y-%m-%d %H:%M:%S"), id))
    conn.commit()
    conn.close()

def delete_data(id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM trocas_tonner WHERE id = ?", (id,))
    conn.commit()
    conn.close()

def get_registro_by_id(id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM trocas_tonner WHERE id = ?", (id,))
    registro = c.fetchone()
    conn.close()
    return registro

# ==================== FUNÇÕES ESTOQUE ====================
def load_estoque():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM estoque_tonner ORDER BY modelo", conn)
    conn.close()
    return df

def update_estoque(id, quantidade, quantidade_minima, localizacao, observacoes):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        c.execute("SELECT id, modelo FROM estoque_tonner WHERE id = ?", (id,))
        existe = c.fetchone()
        
        if not existe:
            conn.close()
            return False, f"ID {id} não encontrado no banco de dados!"
        
        c.execute('''UPDATE estoque_tonner 
                     SET quantidade = ?, quantidade_minima = ?, localizacao = ?, 
                         observacoes = ?, ultima_atualizacao = ?
                     WHERE id = ?''',
                  (quantidade, quantidade_minima, localizacao, observacoes, 
                   datetime.now().strftime("%Y-%m-%d %H:%M:%S"), id))
        conn.commit()
        
        if c.rowcount > 0:
            conn.close()
            return True, f"✅ {existe[1]} atualizado com sucesso! Nova quantidade: {quantidade}"
        else:
            conn.close()
            return False, "Nenhum registro foi atualizado"
    except Exception as e:
        return False, f"Erro: {str(e)}"

def adicionar_estoque(modelo, quantidade, quantidade_minima, localizacao, observacoes):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        c.execute("SELECT id FROM estoque_tonner WHERE modelo = ?", (modelo,))
        existe = c.fetchone()
        
        if existe:
            conn.close()
            return False, f"Modelo '{modelo}' já existe no estoque!"
        
        c.execute('''INSERT INTO estoque_tonner 
                     (modelo, quantidade, quantidade_minima, localizacao, ultima_atualizacao, observacoes)
                     VALUES (?, ?, ?, ?, ?, ?)''',
                  (modelo, quantidade, quantidade_minima, localizacao, 
                   datetime.now().strftime("%Y-%m-%d %H:%M:%S"), observacoes))
        conn.commit()
        conn.close()
        return True, f"Modelo {modelo} adicionado com sucesso!"
    except Exception as e:
        return False, f"Erro ao adicionar: {str(e)}"

def deletar_estoque(id):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("DELETE FROM estoque_tonner WHERE id = ?", (id,))
        conn.commit()
        
        if c.rowcount > 0:
            conn.close()
            return True, "Item removido com sucesso!"
        else:
            conn.close()
            return False, "Item não encontrado!"
    except Exception as e:
        return False, f"Erro: {str(e)}"

def baixar_estoque_por_modelo(modelo, quantidade=1):
    """Dá baixa no estoque automaticamente quando uma troca é registrada"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Verificar se o modelo existe no estoque
        c.execute("SELECT id, quantidade FROM estoque_tonner WHERE modelo = ?", (modelo,))
        existe = c.fetchone()
        
        if not existe:
            conn.close()
            return False, f"Modelo '{modelo}' não encontrado no estoque! Estoque não foi alterado."
        
        id_estoque, qtd_atual = existe
        nova_qtd = qtd_atual - quantidade
        
        if nova_qtd < 0:
            conn.close()
            return False, f"Estoque insuficiente! Atual: {qtd_atual}, Tentando baixar: {quantidade}"
        
        # Atualizar estoque
        c.execute('''UPDATE estoque_tonner 
                     SET quantidade = ?, ultima_atualizacao = ?
                     WHERE id = ?''',
                  (nova_qtd, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), id_estoque))
        conn.commit()
        conn.close()
        
        return True, f"✅ Baixa automática: {quantidade} unidade(s) de {modelo} removida(s) do estoque. Novo estoque: {nova_qtd}"
    except Exception as e:
        return False, f"Erro ao dar baixa no estoque: {str(e)}"

# ==================== FUNÇÕES PARA RELATÓRIOS PDF ====================
def gerar_relatorio_pdf_simples(df_trocas, df_estoque, tipo_relatorio="completo"):
    """Gera relatório PDF sem acentos"""
    
    class PDF(FPDF):
        def header(self):
            self.set_font('Arial', 'B', 12)
            self.cell(0, 10, 'Sitcon - Sistema de Controle de Tonner', 0, 1, 'C')
            self.set_font('Arial', 'I', 8)
            self.cell(0, 5, 'Hospital Municipal - HMPB', 0, 1, 'C')
            self.ln(5)
            self.line(10, 25, 200, 25)
            self.ln(5)
        
        def footer(self):
            self.set_y(-15)
            self.set_font('Arial', 'I', 8)
            self.cell(0, 10, f'Pagina {self.page_no()}', 0, 0, 'C')
    
    pdf = PDF()
    pdf.add_page()
    
    # Resumo
    pdf.set_font('Arial', 'B', 11)
    pdf.cell(0, 8, "RESUMO GERAL", 0, 1)
    pdf.set_font('Arial', '', 10)
    pdf.cell(0, 6, f"Total de trocas: {len(df_trocas)}", 0, 1)
    pdf.cell(0, 6, f"Total de impressoes: {df_trocas['contador'].sum():,}", 0, 1)
    pdf.cell(0, 6, f"Total em estoque: {df_estoque['quantidade'].sum()}", 0, 1)
    pdf.ln(5)
    
    # Trocas por setor
    if tipo_relatorio == "completo" or tipo_relatorio == "trocas":
        pdf.set_font('Arial', 'B', 11)
        pdf.cell(0, 8, "TROCAS POR SETOR", 0, 1)
        pdf.set_font('Arial', '', 9)
        for setor, qtd in df_trocas['setor'].value_counts().head(10).items():
            setor_clean = str(setor)[:30]
            pdf.cell(0, 5, f"- {setor_clean}: {qtd}", 0, 1)
        pdf.ln(5)
        
        pdf.set_font('Arial', 'B', 11)
        pdf.cell(0, 8, "TROCAS POR TECNICO", 0, 1)
        pdf.set_font('Arial', '', 9)
        for tecnico, qtd in df_trocas['tecnico'].value_counts().head(10).items():
            tecnico_clean = str(tecnico)[:30]
            pdf.cell(0, 5, f"- {tecnico_clean}: {qtd}", 0, 1)
        pdf.ln(5)
    
    # Estoque
    if tipo_relatorio == "completo" or tipo_relatorio == "estoque":
        pdf.set_font('Arial', 'B', 11)
        pdf.cell(0, 8, "ESTOQUE ATUAL", 0, 1)
        pdf.set_font('Arial', '', 9)
        for _, row in df_estoque.iterrows():
            pdf.cell(0, 5, f"- {row['modelo']}: {row['quantidade']} und (Min: {row['quantidade_minima']})", 0, 1)
    
    # Retornar como bytes
    return bytes(pdf.output(dest='S'))

def gerar_relatorio_trocas_periodo_simples(df, data_inicio, data_fim):
    """Gera relatório específico para um período"""
    df_filtrado = df[(pd.to_datetime(df['data']) >= pd.to_datetime(data_inicio)) &
                     (pd.to_datetime(df['data']) <= pd.to_datetime(data_fim))]
    
    if len(df_filtrado) == 0:
        return None
    
    class PDF(FPDF):
        def header(self):
            self.set_font('Arial', 'B', 12)
            self.cell(0, 10, 'Sitcon - Relatorio de Trocas por Periodo', 0, 1, 'C')
            self.set_font('Arial', 'I', 8)
            self.cell(0, 5, f'Periodo: {data_inicio} a {data_fim}', 0, 1, 'C')
            self.ln(5)
            self.line(10, 25, 200, 25)
            self.ln(5)
        
        def footer(self):
            self.set_y(-15)
            self.set_font('Arial', 'I', 8)
            self.cell(0, 10, f'Pagina {self.page_no()}', 0, 0, 'C')
    
    pdf = PDF()
    pdf.add_page()
    
    # Resumo
    pdf.set_font('Arial', 'B', 10)
    pdf.cell(0, 8, "RESUMO DO PERIODO", 0, 1)
    pdf.set_font('Arial', '', 10)
    pdf.cell(0, 6, f"Total de trocas: {len(df_filtrado)}", 0, 1)
    pdf.cell(0, 6, f"Total de impressoes: {df_filtrado['contador'].sum():,}", 0, 1)
    pdf.cell(0, 6, f"Media por troca: {df_filtrado['contador'].mean():,.0f}", 0, 1)
    pdf.ln(5)
    
    # Trocas por setor no periodo
    pdf.set_font('Arial', 'B', 10)
    pdf.cell(0, 8, "TROCAS POR SETOR NO PERIODO", 0, 1)
    pdf.set_font('Arial', '', 9)
    for setor, qtd in df_filtrado['setor'].value_counts().head(10).items():
        setor_clean = str(setor)[:30]
        pdf.cell(0, 5, f"- {setor_clean}: {qtd}", 0, 1)
    pdf.ln(5)
    
    # Lista de trocas
    pdf.set_font('Arial', 'B', 10)
    pdf.cell(0, 8, "LISTA DE TROCAS", 0, 1)
    pdf.set_font('Arial', '', 8)
    
    for _, row in df_filtrado.head(30).iterrows():
        pdf.cell(0, 5, f"{row['data']} - {row['setor']} - {row['modelo']} - {row['tecnico']} - {row['contador']}", 0, 1)
    
    # Retornar como bytes
    return bytes(pdf.output(dest='S'))

# ==================== PÁGINA DE ESTOQUE ====================
def pagina_estoque():
    st.header("📦 Controle de Estoque de Tonners")
    
    if 'mensagem_sucesso' not in st.session_state:
        st.session_state.mensagem_sucesso = None
    if 'mensagem_erro' not in st.session_state:
        st.session_state.mensagem_erro = None
    
    if st.session_state.mensagem_sucesso:
        st.success(st.session_state.mensagem_sucesso)
        st.session_state.mensagem_sucesso = None
    if st.session_state.mensagem_erro:
        st.error(st.session_state.mensagem_erro)
        st.session_state.mensagem_erro = None
    
    col_refresh, col_vazio = st.columns([1, 5])
    with col_refresh:
        if st.button("🔄 Atualizar Dados", width='stretch', type="primary"):
            st.cache_data.clear()
            st.rerun()
    
    df_estoque = load_estoque()
    tab1, tab2, tab3 = st.tabs(["📊 Visão Geral", "➕ Adicionar Item", "✏️ Gerenciar Estoque"])
    
    with tab1:
        st.subheader("📊 Status do Estoque")
        df_estoque = load_estoque()
        
        if len(df_estoque) > 0:
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                total_tonners = df_estoque['quantidade'].sum()
                st.metric("Total em Estoque", f"{total_tonners} und")
            with col2:
                st.metric("Modelos Diferentes", df_estoque['modelo'].nunique())
            with col3:
                estoque_baixo = len(df_estoque[df_estoque['quantidade'] <= df_estoque['quantidade_minima']])
                st.metric("⚠️ Estoque Baixo", f"{estoque_baixo} modelos")
            with col4:
                st.metric("Valor Estimado", f"R$ {total_tonners * 200:,.0f}")
            
            st.markdown("---")
            st.subheader("📋 Lista de Estoque")
            
            df_exibicao = df_estoque.copy()
            df_exibicao['Status'] = df_exibicao.apply(
                lambda row: '🔴 Critico' if row['quantidade'] == 0 
                else '🟡 Baixo' if row['quantidade'] <= row['quantidade_minima']
                else '🟢 Normal', axis=1
            )
            
            st.dataframe(
                df_exibicao[['modelo', 'quantidade', 'quantidade_minima', 'Status', 'localizacao', 'observacoes']],
                width='stretch',
                hide_index=True
            )
        else:
            st.info("Nenhum item cadastrado no estoque")
    
    with tab2:
        st.subheader("➕ Adicionar Novo Modelo ao Estoque")
        with st.form("form_novo_estoque"):
            col1, col2 = st.columns(2)
            with col1:
                novo_modelo = st.text_input("Modelo do Tonner*", placeholder="Ex: 203, 201, Pantum...")
                nova_quantidade = st.number_input("Quantidade Inicial*", min_value=0, step=1, value=5)
                nova_localizacao = st.text_input("Localizacao", placeholder="Ex: Prateleira A1, Armario 2...")
            with col2:
                nova_quantidade_minima = st.number_input("Quantidade Minima de Alerta*", min_value=0, step=1, value=5)
                novas_observacoes = st.text_area("Observacoes", placeholder="Informacoes adicionais...")
            
            submitted = st.form_submit_button("➕ Adicionar ao Estoque", width='stretch')
            if submitted and novo_modelo:
                sucesso, mensagem = adicionar_estoque(novo_modelo, nova_quantidade, nova_quantidade_minima, 
                                    nova_localizacao, novas_observacoes)
                if sucesso:
                    st.session_state.mensagem_sucesso = mensagem
                else:
                    st.session_state.mensagem_erro = mensagem
                st.rerun()
    
    with tab3:
        st.subheader("✏️ Gerenciar Estoque")
        df_estoque = load_estoque()
        
        if len(df_estoque) > 0:
            modelo_selecionado = st.selectbox(
                "Selecione o modelo para gerenciar",
                options=df_estoque['modelo'].tolist(),
                key="select_modelo_estoque"
            )
            
            if modelo_selecionado:
                item = df_estoque[df_estoque['modelo'] == modelo_selecionado].iloc[0]
                item_id = int(item['id'])
                item_modelo = item['modelo']
                item_qtd = int(item['quantidade'])
                item_qtd_min = int(item['quantidade_minima'])
                item_local = item['localizacao'] if item['localizacao'] else ""
                item_obs = item['observacoes'] if item['observacoes'] else ""
                
                col1, col2 = st.columns(2)
                
                with col1:
                    with st.form("form_editar_estoque"):
                        nova_qtd = st.number_input("Quantidade Atual", min_value=0, value=item_qtd, step=1)
                        nova_qtd_min = st.number_input("Quantidade Minima", min_value=0, value=item_qtd_min, step=1)
                        nova_local = st.text_input("Localizacao", value=item_local)
                        novas_obs = st.text_area("Observacoes", value=item_obs)
                        
                        if st.form_submit_button("💾 Salvar Alteracoes", width='stretch'):
                            sucesso, mensagem = update_estoque(item_id, nova_qtd, nova_qtd_min, nova_local, novas_obs)
                            if sucesso:
                                st.session_state.mensagem_sucesso = mensagem
                            else:
                                st.session_state.mensagem_erro = mensagem
                            st.rerun()
                
                with col2:
                    st.info(f"📦 Quantidade atual: **{item_qtd}** unidades")
                    if item_qtd > 0:
                        qtd_baixa = st.number_input("Quantidade para dar baixa", min_value=1, max_value=item_qtd, value=1)
                        if st.button("⬇️ Dar Baixa", width='stretch'):
                            sucesso, mensagem = update_estoque(item_id, item_qtd - qtd_baixa, item_qtd_min, item_local, item_obs)
                            if sucesso:
                                st.session_state.mensagem_sucesso = mensagem
                            else:
                                st.session_state.mensagem_erro = mensagem
                            st.rerun()
                    
                    qtd_adicionar = st.number_input("Quantidade para adicionar", min_value=1, value=5)
                    if st.button("➕ Adicionar", width='stretch'):
                        sucesso, mensagem = update_estoque(item_id, item_qtd + qtd_adicionar, item_qtd_min, item_local, item_obs)
                        if sucesso:
                            st.session_state.mensagem_sucesso = mensagem
                        else:
                            st.session_state.mensagem_erro = mensagem
                        st.rerun()
        else:
            st.info("Nenhum item no estoque.")

# ==================== PÁGINA DE COMPARATIVOS ====================
def pagina_comparativos(df):
    st.subheader("📊 Analises Comparativas")
    
    if len(df) == 0:
        st.warning("Sem dados para analise comparativa")
        return
    
    tab1, tab2, tab3, tab4 = st.tabs([
        "📅 Comparativo Mensal", 
        "📈 Comparativo por Periodo",
        "🏆 Ranking por Setor",
        "📊 Analise de Desempenho"
    ])
    
    with tab1:
        st.markdown("### Comparativo Mensal de Trocas")
        df_copy = df.copy()
        df_copy['data_obj'] = pd.to_datetime(df_copy['data'])
        df_copy['mes_nome'] = df_copy['data_obj'].dt.strftime('%Y-%m')
        
        comparativo_mensal = df_copy.groupby('mes_nome').agg({
            'id': 'count',
            'contador': 'sum'
        }).rename(columns={'id': 'total_trocas', 'contador': 'total_impressoes'}).reset_index()
        comparativo_mensal['media_impressoes'] = comparativo_mensal['total_impressoes'] / comparativo_mensal['total_trocas']
        
        col1, col2 = st.columns(2)
        with col1:
            fig_mensal = px.bar(comparativo_mensal, x='mes_nome', y='total_trocas', title="Total de Trocas por Mes")
            st.plotly_chart(fig_mensal, width='stretch')
        with col2:
            fig_media = px.line(comparativo_mensal, x='mes_nome', y='media_impressoes', title="Media de Impressoes", markers=True)
            st.plotly_chart(fig_media, width='stretch')
        
        st.dataframe(comparativo_mensal, width='stretch')
    
    with tab2:
        st.markdown("### Comparativo por Periodo")
        col1, col2 = st.columns(2)
        with col1:
            periodo1_inicio = st.date_input("Periodo 1 - Inicio", value=pd.to_datetime(df['data']).min())
            periodo1_fim = st.date_input("Periodo 1 - Fim", value=pd.to_datetime(df['data']).max())
        with col2:
            periodo2_inicio = st.date_input("Periodo 2 - Inicio", value=pd.to_datetime(df['data']).min())
            periodo2_fim = st.date_input("Periodo 2 - Fim", value=pd.to_datetime(df['data']).max())
        
        if st.button("Comparar Periodos", width='stretch'):
            df_p1 = df[(pd.to_datetime(df['data']) >= pd.to_datetime(periodo1_inicio)) & (pd.to_datetime(df['data']) <= pd.to_datetime(periodo1_fim))]
            df_p2 = df[(pd.to_datetime(df['data']) >= pd.to_datetime(periodo2_inicio)) & (pd.to_datetime(df['data']) <= pd.to_datetime(periodo2_fim))]
            
            comp_df = pd.DataFrame({
                'Metrica': ['Total Trocas', 'Total Impressoes', 'Media Impressoes'],
                'Periodo 1': [len(df_p1), df_p1['contador'].sum(), df_p1['contador'].mean()],
                'Periodo 2': [len(df_p2), df_p2['contador'].sum(), df_p2['contador'].mean()]
            })
            st.dataframe(comp_df, width='stretch')
    
    with tab3:
        st.markdown("### Ranking por Setor")
        top_setores = df['setor'].value_counts().head(5)
        fig_top = px.bar(x=top_setores.values, y=top_setores.index, orientation='h', title="Top 5 Setores")
        st.plotly_chart(fig_top, width='stretch')
    
    with tab4:
        st.markdown("### Analise de Desempenho")
        perf_tec = df.groupby('tecnico')['contador'].mean().sort_values(ascending=False)
        st.dataframe(perf_tec, width='stretch')

# ==================== SIDEBAR E MENU PRINCIPAL ====================
if 'menu_selecionado' not in st.session_state:
    st.session_state.menu_selecionado = "📈 Dashboard"

st.sidebar.markdown("---")
if st.sidebar.button("**Sitcon**", use_container_width=True):
    st.session_state.menu_selecionado = "📈 Dashboard"
    st.rerun()

with st.spinner("Carregando dados..."):
    df = load_data()

menu_options = ["📈 Dashboard", "📝 Registrar Troca", "✏️ Editar/Excluir", "📋 Histórico", "📦 Estoque", "📤 Importar Planilha", "⚙️ Análises", "📊 Comparativos"]
menu = st.sidebar.selectbox("Menu Principal", options=menu_options, index=menu_options.index(st.session_state.menu_selecionado))

if menu != st.session_state.menu_selecionado:
    st.session_state.menu_selecionado = menu

# ==================== PÁGINA DASHBOARD ====================
if menu == "📈 Dashboard":
    st.markdown('<div class="main-header"><h1>🖨️ Dashboard de Troca de Tonner</h1><p>Hospital Municipal - HMPB</p></div>', unsafe_allow_html=True)
    
    if len(df) > 0:
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.markdown('<div class="metric-card">', unsafe_allow_html=True)
            st.metric("Total de Trocas", len(df))
            st.markdown('</div>', unsafe_allow_html=True)
        with col2:
            st.markdown('<div class="metric-card">', unsafe_allow_html=True)
            st.metric("Media de Impressões", f"{df['contador'].mean():,.0f}")
            st.markdown('</div>', unsafe_allow_html=True)
        with col3:
            st.markdown('<div class="metric-card">', unsafe_allow_html=True)
            st.metric("Técnicos Ativos", df['tecnico'].nunique())
            st.markdown('</div>', unsafe_allow_html=True)
        with col4:
            st.markdown('<div class="metric-card">', unsafe_allow_html=True)
            st.metric("Setores Atendidos", df['setor'].nunique())
            st.markdown('</div>', unsafe_allow_html=True)
        
        st.markdown("---")
        
        # RELATÓRIOS PDF
        st.subheader("📄 Gerar Relatórios")
        col1, col2, col3 = st.columns(3)

        with col1:
            if st.button("📊 Relatorio Completo", width='stretch', type="primary"):
                with st.spinner("Gerando relatorio..."):
                    pdf_bytes = gerar_relatorio_pdf_simples(df, load_estoque(), "completo")
                    if pdf_bytes:
                        st.download_button(
                            label="📥 Baixar PDF",
                            data=pdf_bytes,
                            file_name=f"relatorio_completo_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
                            mime="application/pdf"
                        )

        with col2:
            if st.button("📋 Relatorio de Trocas", width='stretch'):
                with st.spinner("Gerando relatorio..."):
                    pdf_bytes = gerar_relatorio_pdf_simples(df, load_estoque(), "trocas")
                    if pdf_bytes:
                        st.download_button(
                            label="📥 Baixar PDF",
                            data=pdf_bytes,
                            file_name=f"relatorio_trocas_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
                            mime="application/pdf"
                        )

        with col3:
            if st.button("📦 Relatorio de Estoque", width='stretch'):
                with st.spinner("Gerando relatorio..."):
                    pdf_bytes = gerar_relatorio_pdf_simples(df, load_estoque(), "estoque")
                    if pdf_bytes:
                        st.download_button(
                            label="📥 Baixar PDF",
                            data=pdf_bytes,
                            file_name=f"relatorio_estoque_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
                            mime="application/pdf"
                        )

        st.markdown("---")
        st.subheader("📅 Relatorio por Periodo")

        col1, col2, col3 = st.columns([2, 2, 1])
        with col1:
            data_inicio_rel = st.date_input("Data Inicial", value=datetime.now() - timedelta(days=30))
        with col2:
            data_fim_rel = st.date_input("Data Final", value=datetime.now())
        with col3:
            if st.button("📄 Gerar PDF", width='stretch'):
                with st.spinner("Gerando relatorio..."):
                    pdf_bytes = gerar_relatorio_trocas_periodo_simples(df, data_inicio_rel, data_fim_rel)
                    if pdf_bytes:
                        st.download_button(
                            label="📥 Baixar PDF",
                            data=pdf_bytes,
                            file_name=f"relatorio_periodo_{data_inicio_rel}_{data_fim_rel}.pdf",
                            mime="application/pdf"
                        )
                    else:
                        st.warning("Nenhum dado encontrado no periodo!")
        
        st.markdown("---")
        
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("📊 Trocas por Setor")
            df_setor = df['setor'].value_counts().head(10)
            fig = px.bar(df_setor, x=df_setor.index, y=df_setor.values, title="Top 10 Setores", color=df_setor.values, color_continuous_scale='Blues')
            st.plotly_chart(fig, width='stretch')
        
        with col2:
            st.subheader("👨‍🔧 Trocas por Técnico")
            fig = px.pie(values=df['tecnico'].value_counts().values, names=df['tecnico'].value_counts().index, title="Distribuicao por Tecnico")
            st.plotly_chart(fig, width='stretch')
        
        st.subheader("📅 Evolucao Temporal")
        df['data_obj'] = pd.to_datetime(df['data'])
        df_daily = df.groupby(df['data_obj']).size().reset_index(name='trocas')
        fig = px.line(df_daily, x='data_obj', y='trocas', title="Trocas por Dia", markers=True)
        st.plotly_chart(fig, width='stretch')
        
        st.subheader("📋 Ultimas Trocas")
        st.dataframe(df.head(10)[['data', 'setor', 'modelo', 'tecnico', 'contador']], width='stretch')
    else:
        st.info("📭 Nenhum dado cadastrado ainda.")

# ==================== PÁGINA REGISTRAR TROCA (COM BOTÃO NOVO) ====================
elif menu == "📝 Registrar Troca":
    st.header("📝 Registrar Nova Troca")
    
    # Inicializar session state
    if 'troca_sucesso' not in st.session_state:
        st.session_state.troca_sucesso = None
    if 'troca_erro' not in st.session_state:
        st.session_state.troca_erro = None
    if 'reset_form' not in st.session_state:
        st.session_state.reset_form = False
    
    # Botão para limpar formulário
    col_btn, col_vazio = st.columns([1, 5])
    with col_btn:
        if st.button("🔄 Novo Registro", width='stretch', type="secondary"):
            st.session_state.reset_form = True
            st.rerun()
    
    st.markdown("---")
    
    # Exibir mensagens
    if st.session_state.troca_sucesso:
        st.success(st.session_state.troca_sucesso)
        st.session_state.troca_sucesso = None
    if st.session_state.troca_erro:
        st.error(st.session_state.troca_erro)
        st.session_state.troca_erro = None
    
    # Definir valores padrão (vazios se reset_form for True)
    if st.session_state.reset_form:
        default_setor = ""
        default_modelo = ""
        default_n_os = ""
        default_solicitante = ""
        default_tecnico = ""
        default_contador = 0
        st.session_state.reset_form = False
    else:
        default_setor = ""
        default_modelo = ""
        default_n_os = ""
        default_solicitante = ""
        default_tecnico = ""
        default_contador = 0
    
    with st.form("form_troca"):
        col1, col2 = st.columns(2)
        with col1:
            setor = st.text_input("Setor*", value=default_setor)
            data = st.date_input("Data*", datetime.now())
            modelo = st.text_input("Modelo*", value=default_modelo, 
                                   placeholder="Ex: 203, 201, Phantom Toner...")
        with col2:
            n_os = st.text_input("N° OS*", value=default_n_os)
            solicitante = st.text_input("Solicitante*", value=default_solicitante)
            tecnico = st.text_input("Tecnico*", value=default_tecnico)
            contador = st.number_input("Contador*", min_value=0, step=1000, value=default_contador)
        
        submitted = st.form_submit_button("✅ Registrar", width='stretch', type="primary")
        
        if submitted:
            if all([setor, modelo, n_os, solicitante, tecnico]):
                # Verificar se o modelo existe no estoque
                df_estoque = load_estoque()
                if modelo in df_estoque['modelo'].values:
                    # Salvar troca e dar baixa no estoque
                    sucesso, mensagem = save_data(setor, data.strftime("%Y-%m-%d"), modelo, n_os, solicitante, tecnico, contador)
                    if sucesso:
                        st.session_state.troca_sucesso = f"✅ Troca registrada! {mensagem}"
                        st.balloons()
                        st.session_state.reset_form = True  # Limpar após salvar
                    else:
                        st.session_state.troca_erro = mensagem
                    st.rerun()
                else:
                    st.session_state.troca_erro = f"❌ Modelo '{modelo}' não encontrado no estoque! Cadastre-o primeiro na aba Estoque."
                    st.rerun()
            else:
                st.error("❌ Por favor, preencha todos os campos obrigatórios!")

# ==================== PÁGINA EDITAR/EXCLUIR ====================
elif menu == "✏️ Editar/Excluir":
    st.header("✏️ Editar/Excluir Registro")
    if len(df) > 0:
        busca = st.text_input("Buscar:", "")
        df_exibir = df.copy()
        if busca:
            df_exibir = df_exibir[df_exibir['setor'].str.contains(busca, case=False, na=False) |
                                  df_exibir['solicitante'].str.contains(busca, case=False, na=False)]
        st.dataframe(df_exibir[['id', 'data', 'setor', 'modelo', 'tecnico']], width='stretch', hide_index=True)
        
        id_sel = st.number_input("ID do registro:", min_value=1, step=1)
        if id_sel:
            registro = get_registro_by_id(id_sel)
            if registro:
                if st.button("🗑️ Excluir", width='stretch'):
                    delete_data(id_sel)
                    st.success("Registro excluido!")
                    st.rerun()
                with st.form("edit_form"):
                    setor_e = st.text_input("Setor", value=registro[1])
                    data_e = st.date_input("Data", value=pd.to_datetime(registro[2]))
                    if st.form_submit_button("💾 Salvar"):
                        update_data(id_sel, setor_e, data_e.strftime("%Y-%m-%d"), registro[3], registro[4], registro[5], registro[6], registro[7])
                        st.success("Atualizado!")
                        st.rerun()
    else:
        st.info("📭 Nenhum registro cadastrado ainda.")

# ==================== PÁGINA HISTÓRICO ====================
elif menu == "📋 Histórico":
    st.header("📋 Historico")
    if len(df) > 0:
        st.dataframe(df[['data', 'setor', 'modelo', 'tecnico', 'contador']], width='stretch', hide_index=True)
        csv = df.to_csv(index=False).encode('utf-8')
        st.download_button("📥 Exportar CSV", csv, "historico.csv", "text/csv")
    else:
        st.info("Nenhum registro encontrado")

# ==================== PÁGINA ESTOQUE ====================
elif menu == "📦 Estoque":
    pagina_estoque()

# ==================== PÁGINA IMPORTAR PLANILHA ====================
elif menu == "📤 Importar Planilha":
    st.header("📤 Importar Planilha")
    arquivo = st.file_uploader("Escolha arquivo Excel/CSV", type=['xlsx', 'csv'])
    if arquivo:
        df_import = pd.read_excel(arquivo) if arquivo.name.endswith('xlsx') else pd.read_csv(arquivo)
        st.dataframe(df_import.head())
        if st.button("Importar"):
            for _, row in df_import.iterrows():
                save_data(row['SETOR'], str(row['DATA']), row['MODELO'], str(row['N° OS']), row['SOLICITANTE'], row['TÉCNICO'], row['CONTADOR'])
            st.success("Importado!")
            st.rerun()

# ==================== PÁGINA ANÁLISES ====================
elif menu == "⚙️ Análises":
    st.header("⚙️ Analises")
    if len(df) > 0:
        st.subheader("Consumo por Setor")
        consumo = df.groupby('setor').agg({'contador': 'sum', 'id': 'count'}).rename(columns={'id': 'trocas'})
        st.dataframe(consumo, width='stretch')
    else:
        st.info("Sem dados para analise")

# ==================== PÁGINA COMPARATIVOS ====================
elif menu == "📊 Comparativos":
    st.markdown('<div class="main-header"><h1>📊 Analises Comparativas</h1></div>', unsafe_allow_html=True)
    pagina_comparativos(df)

# ==================== RODAPÉ ====================
st.markdown("---")
st.markdown("""
    <div style='text-align: center; padding: 20px; color: #555;'>
        © 2026 - Sistema de Controle de Tonner | Desenvolvido por <strong>Edson Menezes</strong>
    </div>
""", unsafe_allow_html=True)