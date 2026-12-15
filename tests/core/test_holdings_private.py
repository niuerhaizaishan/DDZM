import pytest
from sqlalchemy import select

from .test_stocks import pilot, buy, quote
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.query_push import set_query_push_groups
from dzmm_bot.core.schema import OutboundRecord
from dzmm_bot.core.service import CoreService
from dzmm_bot.runtime.contracts import InboundMessage


@pytest.mark.parametrize('content', ['/我的持仓', '/我的持股', '/股市 持仓'])
@pytest.mark.parametrize('has_private', [False, True])
@pytest.mark.parametrize('has_position', [False, True])
def test_holdings_detail_never_appears_in_group(pilot, monkeypatch, content, has_private, has_position):
    repo, factory, now, _, gid = pilot
    if has_position:
        buy(repo, now)
    # Even a configured public-query broadcast destination cannot receive detail.
    set_query_push_groups(repo, '/股市', [gid])
    if has_private:
        repo.upsert_direct_chats([('player', 'private-player')], now)
    monkeypatch.setattr('dzmm_bot.core.stocks.TencentStockFeed.quotes', lambda *args: quote(now))
    service = CoreService(repo, GroupCommandHandler(repo))
    message = InboundMessage('portfolio', 'player', content, now, chatroom_id='group-1')
    service.receive_inbound(message)
    service.receive_inbound(message)
    with factory() as session:
        rows = list(session.scalars(select(OutboundRecord)))
    public = [row for row in rows if row.destination_chatroom_id == 'group-1']
    private = [row for row in rows if row.destination_chatroom_id == 'private-player']
    assert len(public) == 1
    assert '总持仓' in public[0].text and '持仓盈亏' in public[0].text
    assert all(word not in public[0].text for word in ('001', '均价', '本金', '持股', '最大股东'))
    if has_private:
        assert len(private) == 1
        assert ('均价' if has_position else '没有在持股票') in private[0].text
        assert private[0].delivery_kind == 'direct'
    else:
        assert not private and '请先私聊' in public[0].text
