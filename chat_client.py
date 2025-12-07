from chatui import init_windows, read_command, print_message, end_windows

#!/usr/bin/env python3
import socket
import json
import sys
import threading

# helpers *see server for more details

def make_packet(payload_dict):
    payload_str = json.dumps(payload_dict)
    payload_bytes = payload_str.encode("utf-8")
    length = len(payload_bytes)
    if length > 0xFFFF:
        raise ValueError("Packet too long")
    header = length.to_bytes(2, byteorder="big")
    return header + payload_bytes


def extract_packet_from_buffer(buffer):
    if len(buffer) < 2:
        return None, buffer
    length = int.from_bytes(buffer[:2], "big")
    total_len = 2 + length
    if len(buffer) < total_len:
        return None, buffer
    payload_bytes = buffer[2:total_len]
    remaining = buffer[total_len:]
    payload_str = payload_bytes.decode("utf-8")
    payload_dict = json.loads(payload_str)
    return payload_dict, remaining


#  receiver thread

def receiver_thread(sock):
    # hold bytes until complete packets form
    buffer = b""
    try:
        while True:
            # block waiting
            data = sock.recv(4096)
            if not data:
                # server closed connection
                print_message("*** Disconnected from server")
                break

            buffer += data

            # process all complete packets
            while True:
                packet, remaining = extract_packet_from_buffer(buffer)
                if packet is None:
                    buffer = remaining
                    break
                buffer = remaining 
                handle_incoming_packet(packet)
    except Exception as e:
        print_message(f"*** Receiver error: {e}")
    finally:
        # stop--main thread will close
        pass


def handle_incoming_packet(packet):
    ptype = packet.get("type")

    if ptype == "chat":
        nick = packet.get("nick", "?")
        msg = packet.get("message", "")
        print_message(f"{nick}: {msg}")

    elif ptype == "join":
        nick = packet.get("nick", "?")
        print_message(f"*** {nick} has joined the chat")

    elif ptype == "leave":
        nick = packet.get("nick", "?")
        print_message(f"*** {nick} has left the chat")

    else:
        # unknown packet type
        pass


# main client

def main():
    if len(sys.argv) != 4:
        print(f"Usage: {sys.argv[0]} nick host port", file=sys.stderr)
        sys.exit(1)

    nick = sys.argv[1]
    host = sys.argv[2]
    port = int(sys.argv[3])

    # set up TCP connection
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))

    # send "hello" packet with our nick(name)
    hello_packet = make_packet({
        "type": "hello",
        "nick": nick,
    })
    sock.sendall(hello_packet)

    # clear screen, set up UI
    init_windows()

    # start receiver thread
    t = threading.Thread(target=receiver_thread, args=(sock,), daemon=True)
    t.start()

    try:
        # main send loop
        while True:
            # prompt shows "nick(name)> "
            line = read_command(f"{nick}> ")

            # handle special commands- /q = quit client
            if line == "/q":
                break

            if line.startswith("/"):
                # ignore
                continue

            if line.strip() == "":
                continue

            # send chat packet to server
            chat_packet = make_packet({
                "type": "chat",
                "message": line,
            })
            try:
                sock.sendall(chat_packet)
            except Exception:
                print_message("*** Error sending to server")
                break

    finally:
        try:
            sock.close()
        except Exception:
            pass
        end_windows()


if __name__ == "__main__":
    main()