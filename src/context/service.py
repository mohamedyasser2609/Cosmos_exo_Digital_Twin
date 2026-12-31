"""Public application boundary for future API handlers. No public HTTP writes in M6-2.5."""
from datetime import datetime

from src.contracts.analysis import AnalysisRequest, ModelOutput
from src.contracts.context import AccessGrant, ContextSnapshot, SessionContext
from src.db import PatientIsolatedRepository

from .routing import Deployment, ModelProvider, ModelRegistry, report, route
from .storage import ContextStore, authorize, check_import


class ContextService:
    def __init__(self, store: ContextStore, registry: ModelRegistry):
        self.store = store
        self.registry = registry

    def append_import(self, grant: AccessGrant, snapshot: ContextSnapshot,
                      repo: PatientIsolatedRepository):
        # Use only with the trusted import assigned to this organization.
        authorize(grant, snapshot.session, "append")
        check_import(repo, snapshot)
        self.store.append(grant, snapshot)

    def _load(self, grant: AccessGrant, session: SessionContext, cutoff: datetime):
        snapshot = self.store.read(grant, session, cutoff)
        if snapshot is None:
            raise LookupError("No context recorded by this cutoff")
        return snapshot

    def prepare(self, grant: AccessGrant, request: AnalysisRequest, model_id: str, version: str):
        snapshot = self._load(grant, request.session, request.as_of)
        return route(snapshot, request, self.registry.resolve(model_id, version))

    def preliminary(self, grant: AccessGrant, session: SessionContext,
                    as_of: datetime, previous: SessionContext | None = None):
        # Check authorization on both records, even when clinician and patient match.
        current = self._load(grant, session, as_of)
        prior = self._load(grant, previous, as_of) if previous else None
        return report(current, prior)

    def predict(self, grant: AccessGrant, request: AnalysisRequest, model_id: str,
                version: str, deployment: Deployment, provider: ModelProvider):
        """Optional injected adapter for offline testing. No default model is installed."""
        if deployment.provider != "local":
            raise PermissionError("Local inference disabled")
        status, inputs = self.prepare(grant, request, model_id, version)
        if inputs is None:
            return status, None
        output = ModelOutput.model_validate(provider.predict(inputs).model_dump())
        self.registry.validate_output(inputs, output)
        return status, output
