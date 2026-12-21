# -*- coding: utf-8 -*-
"""Small helpers shared by the Cyllo Studio controllers and models."""
from odoo.orm.registry import _CACHES_BY_KEY


def clear_orm_caches(env, *cache_names):
    """Invalidate ORM method caches."""
    for name in cache_names or tuple(_CACHES_BY_KEY):
        env.transaction.invalidate_ormcache(name)
