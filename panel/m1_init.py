# SPDX-License-Identifier: GPL-3.0-only
# Source: M1_FM_V1.30, 0x08020d0c and 0x08020aac. Each item starts
# with the register. Omit the initial address window (set per tile).
INIT = {
    0x9306: """
        fe ef 36fc 3a05 a44444 a54242 aa8888 ae2b e8110b e30110
        ff61 ac00 ad33 af55 a62a2a a72b2b a81818 a92a2a
        f0020000000005 f1010300061316 f205061f06072f
        f3170c51030162 f40f1f1e01010f f50a11122e2e0f 11
    """,
    0x9307: """
        fe ef 36fc 3a05 21 8698 c90a 8903 e81200 c345 c420 8b80
        ff62 8d22 993e 9d4b 8e0f f0820016150b40 f15598982c31bf
        f242090d0e0a37 f347939117199f 11
    """,
}
