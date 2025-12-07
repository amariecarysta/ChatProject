#!/usr/bin/env python3
import socket
import select
import json
import sys

#  helpers

def make_packet(payload_dict):
    # convert python dict to JSON string
    payload_str = json.dumps(payload_dict)
    payload_bytes = payload_str.encode("utf-8")
    length = len(payload_bytes)
    if length > 0xFFFF: # safety check
        raise ValueError("Packet too long")
    header = length.to_bytes(2, byteorder="big")
    return header + payload_bytes


def extract_packet_from_buffer(buffer):

    # need at least 2 bytes for length header
    if len(buffer) < 2:
        return None, buffer

    length = int.from_bytes(buffer[:2], byteorder="big")
    total_len = 2 + length # header + payload
    if len(buffer) < total_len:
        # Not enough data yet
        return None, buffer

    #slice out the payload bytes and remaining buffer
    payload_bytes = buffer[2:total_len]
    remaining = buffer[total_len:]

    # decode payload bytes
    payload_str = payload_bytes.decode("utf-8")
    payload_dict = json.loads(payload_str)
    return payload_dict, remaining


# server implementation

def broadcast_packet(packet_bytes, clients, exclude_sock=None):
    for sock in list(clients):
        if sock is exclude_sock:
            continue
        try:
            sock.sendall(packet_bytes)
        except Exception:
            # if sending fails, drop client
            clients.remove(sock)
            sock.close()


def main():
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} port", file=sys.stderr)
        sys.exit(1)

    port = int(sys.argv[1])

    # create TCP listening socket
    listen_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listen_sock.bind(("", port))
    listen_sock.listen()
    print(f"Server listening on port {port}")

    clients = set()            # set of connected client sockets
    buffers = {}               # socket -> bytes buffer
    nicks = {}                 # socket -> nickname (string)

    while True:
        # build list of sockets to monitor-- listener + all clients
        read_socks = [listen_sock] + list(clients)

        # wait for any to be readable
        readable, _, _ = select.select(read_socks, [], [])

        for sock in readable:
            if sock is listen_sock:
                # new incoming connection
                conn, addr = listen_sock.accept()
                conn.setblocking(True)
                clients.add(conn)
                buffers[conn] = b""
                # nick(name) will be set once we receive "hello" packet
            else:
                # existing client sent data or disconnected
                try:
                    data = sock.recv(4096)
                except Exception:
                    data = b""

                if not data:
                    # client disconnected
                    old_nick = nicks.get(sock)
                    if old_nick:
                        # show leave message
                        leave_packet = make_packet({
                            "type": "leave",
                            "nick": old_nick,
                        })
                        broadcast_packet(leave_packet, clients, exclude_sock=None)

                    if sock in clients:
                        clients.remove(sock)
                    buffers.pop(sock, None)
                    nicks.pop(sock, None)
                    sock.close()
                    continue

                # append new data to buffer
                buffers[sock] += data

                # process all complete packets in buffer
                while True:
                    packet, remaining = extract_packet_from_buffer(buffers[sock])
                    if packet is None:
                        # no full packet yet
                        buffers[sock] = remaining
                        break

                    buffers[sock] = remaining
                    handle_packet(sock, packet, clients, nicks)


def handle_packet(sock, packet, clients, nicks):
    ptype = packet.get("type")

    if ptype == "hello":
        # client introducing with nick(name)
        nick = packet.get("nick")
        if not nick:
            return

        nicks[sock] = nick

        # broadcast join message to all clients
        join_packet = make_packet({
            "type": "join",
            "nick": nick,
        })
        broadcast_packet(join_packet, clients=clients, exclude_sock=None)

    elif ptype == "chat":
        # incoming chat message from client; broadcast with nick(name)
        nick = nicks.get(sock)
        if not nick:
            # ignore chat without a known nick(name)
            return
        msg = packet.get("message", "")

        # build and broadcast chat packet w/ nick(name)
        chat_packet = make_packet({
            "type": "chat",
            "nick": nick,
            "message": msg,
        })
        broadcast_packet(chat_packet, clients=clients, exclude_sock=None)

    else:
        pass


if __name__ == "__main__":
    main()