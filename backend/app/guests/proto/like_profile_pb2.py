"""T-40 — clase ``LikeProfile`` construida desde el descriptor.

No hay ``protoc`` en la imagen (y ``grpcio-tools`` sería una dependencia mucho
más pesada que el runtime). El descriptor se arma aquí con la API pública de
``protobuf`` y produce la misma clase que generaría ``protoc``; el esquema
canónico sigue siendo ``like_profile.proto``.
"""

from __future__ import annotations

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

FILE_NAME = "like_profile.proto"
PACKAGE = "garena"
MESSAGE = "LikeProfile"

#: (nombre, numero, tipo FieldDescriptorProto). 9=string, 3=int64, 5=int32.
_FIELDS = (
    ("uid", 1, 9),
    ("region", 2, 9),
    ("timestamp", 3, 3),
    ("count", 4, 5),
)


def file_proto() -> descriptor_pb2.FileDescriptorProto:
    proto = descriptor_pb2.FileDescriptorProto(
        name=FILE_NAME, package=PACKAGE, syntax="proto3"
    )
    message = proto.message_type.add()
    message.name = MESSAGE
    for name, number, kind in _FIELDS:
        field = message.field.add()
        field.name = name
        field.number = number
        field.type = kind
        field.label = descriptor_pb2.FieldDescriptorProto.LABEL_OPTIONAL
        if kind == 9:
            field.json_name = name
    return proto


_POOL = descriptor_pool.Default()
try:  # idempotente: el modulo puede importarse dos veces en una sesion
    _POOL.FindFileByName(FILE_NAME)
except KeyError:
    _POOL.Add(file_proto())

LikeProfile = message_factory.GetMessageClass(
    _POOL.FindMessageTypeByName(f"{PACKAGE}.{MESSAGE}")
)

__all__ = ["LikeProfile", "file_proto"]
