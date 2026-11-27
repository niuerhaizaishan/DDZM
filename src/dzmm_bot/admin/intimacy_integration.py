"""Expose intimacy integrations through the existing API-key gateway."""
from fastapi import Depends, Query
from dzmm_bot.core.intimacy_integration import IntimacyAward


def install_intimacy_integration(app, core, authorize, forward):
    @app.get('/api/integration/intimacy', dependencies=[Depends(authorize)])
    def query(platform_id_a: str = Query(min_length=1, max_length=255),
              platform_id_b: str = Query(min_length=1, max_length=255)):
        return forward(lambda: core.integration_intimacy(platform_id_a, platform_id_b))

    @app.post('/api/integration/intimacy/add', dependencies=[Depends(authorize)])
    def award(payload: IntimacyAward):
        return forward(lambda: core.integration_award_intimacy(payload.model_dump()))
