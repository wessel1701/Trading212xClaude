import logging
from typing import List, Tuple

from dash import ALL, Dash, Input, Output, State, dcc, html, dash_table, no_update, ctx

from api_client import Trading212Client
from bot_manager import get_manager
from activity_log import activity_log
from config import BOT_STATUS_INTERVAL_MS, REFRESH_INTERVAL_MS
import watchlist

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(threadName)s] %(levelname)s %(name)s: %(message)s',
)

manager = get_manager('demo')


def _card_style() -> dict:
    return {
        'backgroundColor': '#1c1f26',
        'border': '1px solid #333',
        'padding': '14px',
        'borderRadius': '6px',
    }


def _btn_style(color: str) -> dict:
    return {
        'backgroundColor': color,
        'color': '#fff',
        'border': 'none',
        'padding': '8px 14px',
        'marginRight': '6px',
        'borderRadius': '4px',
        'cursor': 'pointer',
    }


def _cash_card(label: str, value: float, currency: str, color: str = '#e6e6e6') -> html.Div:
    return html.Div(style={**_card_style(), 'textAlign': 'center'}, children=[
        html.Div(label, style={'color': '#9aa', 'fontSize': '13px'}),
        html.Div(f'{value:,.2f} {currency}', style={'fontSize': '22px', 'fontWeight': 'bold', 'color': color}),
    ])


def _running_badge(running: bool) -> html.Span:
    color = '#3fb950' if running else '#888'
    text = 'RUNNING' if running else 'STOPPED'
    return html.Span(text, style={'backgroundColor': color, 'color': '#fff',
                                   'padding': '2px 8px', 'borderRadius': '10px', 'fontSize': '12px'})


app = Dash(__name__, title='Trading212 Dashboard')
app.layout = html.Div(style={
    'fontFamily': 'system-ui, sans-serif',
    'maxWidth': '1200px',
    'margin': '0 auto',
    'padding': '24px',
    'backgroundColor': '#0e1116',
    'color': '#e6e6e6',
    'minHeight': '100vh',
}, children=[
    html.H1('Trading212 Dashboard', style={'marginTop': 0}),

    # ───────────────────────── account mode + cash ─────────────────────────
    html.Div(style={'display': 'flex', 'gap': '16px', 'alignItems': 'center', 'marginBottom': '16px'}, children=[
        html.Label('Account:'),
        dcc.RadioItems(
            id='mode-toggle',
            options=[{'label': 'Demo', 'value': 'demo'}, {'label': 'Live', 'value': 'live'}],
            value='demo',
            inline=True,
            labelStyle={'marginRight': '12px'},
        ),
        html.Span(id='mode-indicator', style={'fontWeight': 'bold', 'color': '#7ad'}),
    ]),

    html.Div(id='cash-cards', style={'display': 'grid', 'gridTemplateColumns': 'repeat(4, 1fr)', 'gap': '12px'}),

    # ───────────────────────── bot controls ─────────────────────────
    html.H2('Bots'),
    html.Div(style={'display': 'grid', 'gridTemplateColumns': '1fr 1fr', 'gap': '16px'}, children=[
        html.Div(style=_card_style(), children=[
            html.H3('Buyer (SMA crossover)', style={'marginTop': 0}),
            html.Div(id='buyer-status', style={'marginBottom': '8px'}),
            html.Div(id='buyer-step', style={'fontStyle': 'italic', 'color': '#9ad', 'minHeight': '1.4em'}),
            html.Div(style={'marginTop': '12px'}, children=[
                html.Button('Start', id='buyer-start', n_clicks=0, style=_btn_style('#1a7f37')),
                html.Button('Stop', id='buyer-stop', n_clicks=0, style=_btn_style('#c44')),
            ]),
        ]),
        html.Div(style=_card_style(), children=[
            html.H3('Seller (drawdown logic)', style={'marginTop': 0}),
            html.Div(id='seller-status', style={'marginBottom': '8px'}),
            html.Div(id='seller-step', style={'fontStyle': 'italic', 'color': '#9ad', 'minHeight': '1.4em'}),
            html.Div(style={'marginTop': '12px'}, children=[
                html.Button('Start', id='seller-start', n_clicks=0, style=_btn_style('#1a7f37')),
                html.Button('Stop', id='seller-stop', n_clicks=0, style=_btn_style('#c44')),
            ]),
        ]),
    ]),

    # ───────────────────────── watchlist ─────────────────────────
    html.H2('Watchlist'),
    html.Div(style={'display': 'flex', 'gap': '8px', 'marginBottom': '12px'}, children=[
        dcc.Input(
            id='watchlist-input',
            type='text',
            placeholder='Ticker(s), comma-separated (e.g. AAPL, MSFT, ASML.AS)',
            style={'flexGrow': 1, 'padding': '8px', 'backgroundColor': '#1c1f26',
                   'color': '#e6e6e6', 'border': '1px solid #333'},
        ),
        html.Button('Add', id='watchlist-add', n_clicks=0, style=_btn_style('#1a7f37')),
    ]),
    html.Div(id='watchlist-chips', style={'display': 'flex', 'flexWrap': 'wrap', 'gap': '6px'}),

    # ───────────────────────── positions ─────────────────────────
    html.H2('Open Positions'),
    dash_table.DataTable(
        id='positions-table',
        columns=[
            {'name': 'Ticker', 'id': 'ticker'},
            {'name': 'Name', 'id': 'name'},
            {'name': 'Qty', 'id': 'quantity', 'type': 'numeric', 'format': {'specifier': '.4f'}},
            {'name': 'Avg', 'id': 'avg_price', 'type': 'numeric', 'format': {'specifier': '.2f'}},
            {'name': 'Last', 'id': 'current_price', 'type': 'numeric', 'format': {'specifier': '.2f'}},
            {'name': 'Cost', 'id': 'cost', 'type': 'numeric', 'format': {'specifier': '.2f'}},
            {'name': 'Value', 'id': 'value', 'type': 'numeric', 'format': {'specifier': '.2f'}},
            {'name': 'P&L', 'id': 'pnl', 'type': 'numeric', 'format': {'specifier': '+.2f'}},
            {'name': 'P&L %', 'id': 'pnl_pct', 'type': 'numeric', 'format': {'specifier': '+.2f'}},
        ],
        style_cell={'backgroundColor': '#1c1f26', 'color': '#e6e6e6', 'border': '1px solid #333', 'padding': '6px'},
        style_header={'backgroundColor': '#262a33', 'fontWeight': 'bold'},
        style_data_conditional=[
            {'if': {'filter_query': '{pnl} > 0', 'column_id': ['pnl', 'pnl_pct']}, 'color': '#3fb950'},
            {'if': {'filter_query': '{pnl} < 0', 'column_id': ['pnl', 'pnl_pct']}, 'color': '#f85149'},
        ],
    ),

    # ───────────────────────── recent activity ─────────────────────────
    html.H2('Recent Activity'),
    html.Div(id='activity-feed', style={
        'backgroundColor': '#1c1f26',
        'border': '1px solid #333',
        'padding': '12px',
        'maxHeight': '300px',
        'overflowY': 'auto',
        'fontFamily': 'Consolas, monospace',
        'fontSize': '13px',
    }),

    # ───────────────────────── timers ─────────────────────────
    dcc.Interval(id='portfolio-tick', interval=REFRESH_INTERVAL_MS, n_intervals=0),
    dcc.Interval(id='status-tick', interval=BOT_STATUS_INTERVAL_MS, n_intervals=0),
])


# ─────────────────────────────── callbacks ───────────────────────────────
@app.callback(Output('mode-indicator', 'children'),
              Input('mode-toggle', 'value'))
def _switch_mode(mode: str):
    manager.switch_mode(mode)
    return f'({mode.upper()})'


@app.callback(
    Output('cash-cards', 'children'),
    Output('positions-table', 'data'),
    Input('portfolio-tick', 'n_intervals'),
    Input('mode-toggle', 'value'),
)
def _refresh_portfolio(_n, _mode):
    currency = 'EUR'
    try:
        cash = manager.client.get_cash() or {}
        info = manager.client.get_account_info() or {}
        currency = info.get('currencyCode', 'EUR')
    except Exception as e:
        return [_cash_card('Error', 0, '', '#f85149'), html.Div(str(e))], []

    try:
        positions_raw = manager.client.get_positions()
    except Exception as e:
        positions_raw = []
        activity_log.log('dashboard', f'positions fetch failed: {e}', level='error')

    cards = [
        _cash_card('Free Cash', float(cash.get('free', 0) or 0), currency),
        _cash_card('Invested', float(cash.get('invested', 0) or 0), currency),
        _cash_card('Total', float(cash.get('total', 0) or 0), currency),
        _cash_card('Result', float(cash.get('result', 0) or 0), currency,
                   color='#3fb950' if (cash.get('result', 0) or 0) >= 0 else '#f85149'),
    ]
    positions = [Trading212Client.flatten_position(p) for p in positions_raw]
    return cards, positions


@app.callback(
    Output('buyer-status', 'children'),
    Output('seller-status', 'children'),
    Output('buyer-step', 'children'),
    Output('seller-step', 'children'),
    Output('activity-feed', 'children'),
    Input('status-tick', 'n_intervals'),
)
def _refresh_status(_n):
    status = manager.status()
    buyer_status = _running_badge(status['buyer_running'])
    seller_status = _running_badge(status['seller_running'])
    buyer_step = '→ ' + activity_log.get_current_step('buyer')
    seller_step = '→ ' + activity_log.get_current_step('seller')

    entries = activity_log.get_entries(limit=50)
    color_map = {'info': '#9ad', 'warn': '#e3b341', 'error': '#f85149'}
    bot_color = {'buyer': '#79c0ff', 'seller': '#ffa657', 'dashboard': '#bbb'}
    feed = [
        html.Div([
            html.Span(e['time'], style={'color': '#888'}),
            html.Span(f' [{e["bot"]}] ', style={'color': bot_color.get(e['bot'], '#bbb'), 'fontWeight': 'bold'}),
            html.Span(e['message'], style={'color': color_map.get(e['level'], '#ddd')}),
        ])
        for e in entries
    ]
    return buyer_status, seller_status, buyer_step, seller_step, feed


@app.callback(
    Output('buyer-start', 'n_clicks'),
    Output('buyer-stop', 'n_clicks'),
    Output('seller-start', 'n_clicks'),
    Output('seller-stop', 'n_clicks'),
    Input('buyer-start', 'n_clicks'),
    Input('buyer-stop', 'n_clicks'),
    Input('seller-start', 'n_clicks'),
    Input('seller-stop', 'n_clicks'),
    prevent_initial_call=True,
)
def _bot_controls(bs, bx, ss, sx):
    trig = ctx.triggered_id
    if trig == 'buyer-start':
        manager.buyer.start()
    elif trig == 'buyer-stop':
        manager.buyer.stop()
    elif trig == 'seller-start':
        manager.seller.start()
    elif trig == 'seller-stop':
        manager.seller.stop()
    return 0, 0, 0, 0


def _render_chips(tickers: List[str]):
    return [
        html.Div(style={
            'backgroundColor': '#262a33', 'padding': '4px 10px', 'borderRadius': '12px',
            'display': 'flex', 'alignItems': 'center', 'gap': '6px',
        }, children=[
            html.Span(t),
            html.Button('×', id={'type': 'wl-remove', 'index': t}, n_clicks=0, style={
                'background': 'transparent', 'border': 'none', 'color': '#f85149',
                'cursor': 'pointer', 'fontSize': '16px', 'lineHeight': '1', 'padding': '0',
            }),
        ])
        for t in tickers
    ]


@app.callback(
    Output('watchlist-chips', 'children'),
    Output('watchlist-input', 'value'),
    Input('watchlist-add', 'n_clicks'),
    Input({'type': 'wl-remove', 'index': ALL}, 'n_clicks'),
    State('watchlist-input', 'value'),
    State({'type': 'wl-remove', 'index': ALL}, 'id'),
)
def _refresh_watchlist(_add_clicks, remove_clicks, input_value, remove_ids):
    trig = ctx.triggered_id

    if trig == 'watchlist-add' and input_value:
        existing = set(watchlist.load())
        for tok in input_value.replace(';', ',').split(','):
            tok = tok.strip()
            if tok:
                existing.add(tok.upper())
        watchlist.save(sorted(existing))
        activity_log.log('dashboard', f'Watchlist updated ({len(existing)} tickers)')
        return _render_chips(watchlist.load()), ''

    if isinstance(trig, dict) and trig.get('type') == 'wl-remove' and remove_clicks and any(remove_clicks):
        to_remove = {rid['index'] for rid, n in zip(remove_ids, remove_clicks) if n}
        tickers = [t for t in watchlist.load() if t not in to_remove]
        watchlist.save(tickers)
        activity_log.log('dashboard', f'Removed {",".join(sorted(to_remove))}')
        return _render_chips(tickers), no_update

    # Initial render
    return _render_chips(watchlist.load()), no_update


if __name__ == '__main__':
    activity_log.log('dashboard', 'Dashboard starting')
    app.run(debug=False, host='127.0.0.1', port=8050)
