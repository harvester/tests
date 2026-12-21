""" Keypair (SSH Key) Component: Base classes

Layer 4: Component and its implementation
"""
from abc import ABC, abstractmethod

from constant import DEFAULT_NAMESPACE


class Base(ABC):
    """User actions (When) and checks (Then): implemented by every strategy, incl. gui"""

    @abstractmethod
    def create(self, name, public_key, namespace=DEFAULT_NAMESPACE):
        """Create a keypair from an OpenSSH public key"""

    @abstractmethod
    def clone(self, source_name, name, namespace=DEFAULT_NAMESPACE):
        """Create keypair `name` as a copy of `source_name`"""

    @abstractmethod
    def delete(self, name, namespace=DEFAULT_NAMESPACE):
        """Delete a keypair"""

    @abstractmethod
    def get_public_key(self, name, namespace=DEFAULT_NAMESPACE):
        """Return the keypair's public key"""

    @abstractmethod
    def wait_for_validated(self, name, namespace, timeout):
        """Wait until Harvester validated the public key"""

    @abstractmethod
    def wait_for_deleted(self, name, namespace, timeout):
        """Wait until the keypair is gone"""


class ApiBase(Base):
    """API strategies (crd/rest) additionally serve test setup and cleanup"""

    @abstractmethod
    def exists(self, name, namespace=DEFAULT_NAMESPACE):
        """True if the keypair exists"""
