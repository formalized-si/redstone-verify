// 8-bit ALU (tools/gen_alu.py).  op = {op1, op0}:
//   00  add       {cout, y} = a + b
//   01  subtract  {cout, y} = a + ~b + 1   (y = a - b mod 2^8; cout = 1 iff a >= b: no borrow)
//   10  AND       y = a & b, cout = 0
//   11  XOR       y = a ^ b, cout = 0
module alu8(input a0, input a1, input a2, input a3, input a4, input a5, input a6, input a7, input b0, input b1, input b2, input b3, input b4, input b5, input b6, input b7, input op0, input op1, output y0, output y1, output y2, output y3, output y4, output y5, output y6, output y7, output cout);
  wire [7:0] a = {a7, a6, a5, a4, a3, a2, a1, a0};
  wire [7:0] b = {b7, b6, b5, b4, b3, b2, b1, b0};
  wire [8:0] sum = {1'b0, a} + {1'b0, b};
  wire [8:0] dif = {1'b0, a} + {1'b0, ~b} + 9'd1;
  wire [8:0] r = op1 ? {1'b0, op0 ? (a ^ b) : (a & b)} : (op0 ? dif : sum);
  assign {cout, y7, y6, y5, y4, y3, y2, y1, y0} = r;
endmodule
