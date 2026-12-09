import pytest
from core.domain.entities.device_backup import DeviceBackup
from core.repositories.encryption_service import EncryptionService
from core.repositories.models import Base
from core.repositories.sqlalchemy_backup_repository import SQLAlchemyBackupRepository
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest.fixture
async def session_factory():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


def _backup(mac="AABBCCDDEEFF", name="b1", source="manual", device_type=None):
    return DeviceBackup(
        device_mac=mac,
        device_type=device_type,
        snapshot={"components": {"switch:0": {"type": "switch", "config": {"x": 1}}}},
        device_ip="192.168.1.100",
        device_name="Test",
        generation="gen2",
        name=name,
        source=source,
    )


class TestSQLAlchemyBackupRepository:
    async def test_it_round_trips_snapshot_with_encryption(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            created = await repo.create(_backup())

            assert created.id is not None
            assert created.sha256 is not None
            assert created.size_bytes > 0

            fetched = await repo.get(created.id)
            assert fetched is not None
            assert fetched.snapshot == {
                "components": {"switch:0": {"type": "switch", "config": {"x": 1}}}
            }
            assert fetched.device_mac == "AABBCCDDEEFF"

    async def test_it_stores_snapshot_encrypted(self, session_factory):
        from core.repositories.models import DeviceBackups
        from sqlalchemy import select

        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            await repo.create(_backup())

            row = (await session.execute(select(DeviceBackups))).scalar_one()
            assert "switch:0" not in row.snapshot_ciphertext

    async def test_it_list_summaries_omits_snapshot_and_filters_by_mac(
        self, session_factory
    ):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            await repo.create(_backup(mac="AABBCCDDEEFF", name="a"))
            await repo.create(_backup(mac="112233445566", name="b"))

            all_summaries = await repo.list_summaries()
            assert len(all_summaries) == 2

            filtered = await repo.list_summaries("AA:BB:CC:DD:EE:FF")
            assert len(filtered) == 1
            assert filtered[0].device_mac == "AABBCCDDEEFF"
            # summary type carries no snapshot attribute
            assert not hasattr(filtered[0], "snapshot")

    async def test_it_paginates_summaries_newest_first(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            created = [await repo.create(_backup(name=f"b{i}")) for i in range(5)]
            newest_first = [c.id for c in reversed(created)]

            page0 = await repo.list_summaries(limit=2, offset=0)
            page1 = await repo.list_summaries(limit=2, offset=2)
            page2 = await repo.list_summaries(limit=2, offset=4)

            assert [s.id for s in page0] == newest_first[0:2]
            assert [s.id for s in page1] == newest_first[2:4]
            assert [s.id for s in page2] == newest_first[4:5]

    async def test_it_counts_summaries_all_and_by_mac(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            await repo.create(_backup(mac="AABBCCDDEEFF"))
            await repo.create(_backup(mac="AABBCCDDEEFF"))
            await repo.create(_backup(mac="112233445566"))

            assert await repo.count_summaries() == 3
            assert await repo.count_summaries("AA:BB:CC:DD:EE:FF") == 2

    async def test_it_filters_summaries_and_count_by_device_type(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            await repo.create(_backup(mac="AABBCCDDEEFF", device_type="SNDM-0013US"))
            await repo.create(_backup(mac="112233445566", device_type="SNDM-0013US"))
            await repo.create(_backup(mac="665544332211", device_type="SNSW-1"))
            await repo.create(_backup(mac="AABBCCDDEEFF"))

            summaries = await repo.list_summaries(device_type="SNDM-0013US")

            assert {s.device_mac for s in summaries} == {
                "AABBCCDDEEFF",
                "112233445566",
            }
            assert await repo.count_summaries(device_type="SNDM-0013US") == 2

    async def test_it_combines_the_device_type_and_mac_filters(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            await repo.create(_backup(mac="AABBCCDDEEFF", device_type="SNDM-0013US"))
            await repo.create(_backup(mac="112233445566", device_type="SNDM-0013US"))
            await repo.create(_backup(mac="AABBCCDDEEFF", device_type="SNSW-1"))

            summaries = await repo.list_summaries(
                "AABBCCDDEEFF", device_type="SNDM-0013US"
            )

            assert [(s.device_mac, s.device_type) for s in summaries] == [
                ("AABBCCDDEEFF", "SNDM-0013US")
            ]
            assert (
                await repo.count_summaries("AABBCCDDEEFF", device_type="SNDM-0013US")
                == 1
            )

    async def test_it_excludes_one_device_from_summaries_and_count(
        self, session_factory
    ):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            await repo.create(_backup(mac="112233445566", device_type="SNDM-0013US"))
            for _ in range(3):
                await repo.create(
                    _backup(mac="AABBCCDDEEFF", device_type="SNDM-0013US")
                )

            summaries = await repo.list_summaries(
                limit=2,
                device_type="SNDM-0013US",
                exclude_mac="aa:bb:cc:dd:ee:ff",
            )

            assert [s.device_mac for s in summaries] == ["112233445566"]
            assert (
                await repo.count_summaries(
                    device_type="SNDM-0013US", exclude_mac="aa:bb:cc:dd:ee:ff"
                )
                == 1
            )

    async def test_it_deletes_a_backup(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            created = await repo.create(_backup())

            assert await repo.delete(created.id) is True
            assert await repo.get(created.id) is None

    async def test_it_returns_false_when_deleting_missing_backup(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())

            assert await repo.delete(9999) is False

    async def test_it_rejects_a_tampered_backup_on_read(self, session_factory):
        from core.repositories.models import DeviceBackups
        from sqlalchemy import select

        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            created = await repo.create(_backup())

            # Corrupt the stored digest so it no longer matches the plaintext.
            row = (
                await session.execute(
                    select(DeviceBackups).where(DeviceBackups.id == created.id)
                )
            ).scalar_one()
            row.sha256 = "deadbeef"
            await session.commit()

            assert await repo.get(created.id) is None


class TestRetention:
    async def test_it_count_for_device_scopes_to_scheduled_by_default(
        self, session_factory
    ):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            await repo.create(_backup(source="scheduled"))
            await repo.create(_backup(source="scheduled"))
            await repo.create(_backup(source="manual"))

            assert await repo.count_for_device("AABBCCDDEEFF") == 2
            assert await repo.count_for_device("AABBCCDDEEFF", source=None) == 3

    async def test_it_keep_latest_n_never_touches_manual_backups(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            for _ in range(4):
                await repo.create(_backup(source="scheduled"))
            manual = await repo.create(_backup(source="manual", name="milestone"))

            deleted = await repo.delete_keeping_latest_n("AABBCCDDEEFF", 2)

            assert deleted == 2
            assert await repo.count_for_device("AABBCCDDEEFF") == 2
            # the manually captured snapshot survives retention
            assert await repo.get(manual.id) is not None

    async def test_it_keep_latest_n_refuses_zero(self, session_factory):
        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            await repo.create(_backup(source="scheduled"))

            deleted = await repo.delete_keeping_latest_n("AABBCCDDEEFF", 0)

            assert deleted == 0
            assert await repo.count_for_device("AABBCCDDEEFF") == 1

    async def test_it_delete_older_than_uses_created_at_and_source(
        self, session_factory
    ):
        from core.repositories.models import DeviceBackups
        from sqlalchemy import select

        async with session_factory() as session:
            repo = SQLAlchemyBackupRepository(session, EncryptionService())
            old = await repo.create(_backup(source="scheduled", name="old"))
            await repo.create(_backup(source="scheduled", name="new"))
            old_manual = await repo.create(_backup(source="manual", name="old-manual"))

            # Backdate the "old" rows well before the cutoff.
            for backup_id in (old.id, old_manual.id):
                row = (
                    await session.execute(
                        select(DeviceBackups).where(DeviceBackups.id == backup_id)
                    )
                ).scalar_one()
                row.created_at = 100
                await session.commit()

            deleted = await repo.delete_older_than("AABBCCDDEEFF", cutoff_ts=1000)

            assert deleted == 1  # only the scheduled old one
            assert await repo.get(old.id) is None
            assert await repo.get(old_manual.id) is not None
