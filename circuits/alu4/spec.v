// 4-bit ALU (tools/gen_alu.py).  op = {op1, op0}:
//   00  add       {cout, y} = a + b
//   01  subtract  {cout, y} = a + ~b + 1   (y = a - b mod 2^4; cout = 1 iff a >= b: no borrow)
//   10  AND       y = a & b, cout = 0
//   11  XOR       y = a ^ b, cout = 0
module alu4(input a0, input a1, input a2, input a3, input b0, input b1, input b2, input b3, input op0, input op1, output y0, output y1, output y2, output y3, output cout);
  wire [3:0] a = {a3, a2, a1, a0};
  wire [3:0] b = {b3, b2, b1, b0};
  wire [4:0] sum = {1'b0, a} + {1'b0, b};
  wire [4:0] dif = {1'b0, a} + {1'b0, ~b} + 5'd1;
  wire [4:0] r = op1 ? {1'b0, op0 ? (a ^ b) : (a & b)} : (op0 ? dif : sum);
  assign {cout, y3, y2, y1, y0} = r;
endmodule
